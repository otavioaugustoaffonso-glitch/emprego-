"""Notificações: no sistema, e-mail (SMTP) e Telegram (Bot API).

Garantia de não repetição: restrição única (usuário, vaga, canal) na tabela notifications.
"""
from __future__ import annotations

import html
import logging
import smtplib
import ssl
from datetime import datetime, timezone
from email.message import EmailMessage
from typing import Any

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Job, JobMatch, Notification, User, UserPreferences
from app.services.credentials import get_credentials
from app.services.normalize import normalize_company

log = logging.getLogger(__name__)

DEFAULT_RULES = {"channels": ["in_app"], "min_score": 70, "all_jobs": False, "companies": [], "remote_only": False}


class NotifyError(Exception):
    pass


def rules_for(prefs: UserPreferences | None) -> dict[str, Any]:
    return {**DEFAULT_RULES, **((prefs.notification_rules if prefs else None) or {})}


def should_notify(rules: dict[str, Any], match: JobMatch, job: Job, favorites: list[str]) -> bool:
    if match.excluded or job.status == "expired":
        return False
    company_hit = False
    cn = normalize_company(job.company_name)
    watch = [normalize_company(c) for c in (rules.get("companies") or []) + (favorites or [])]
    if cn and cn in watch:
        company_hit = True
    if rules.get("remote_only") and job.work_mode != "remote" and not company_hit:
        return False
    if rules.get("all_jobs") or company_hit:
        return True
    return match.score >= int(rules.get("min_score") or 70)


def send_email(creds: dict[str, Any], to: str, subject: str, text: str, html_body: str | None = None) -> None:
    if not creds.get("host") or not to:
        raise NotifyError("SMTP não configurado ou e-mail de destino ausente.")
    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = creds.get("from_email") or creds.get("user")
    msg["To"] = to
    msg.set_content(text)
    if html_body:
        msg.add_alternative(html_body, subtype="html")
    port = int(creds.get("port") or 587)
    try:
        if port == 465:
            with smtplib.SMTP_SSL(creds["host"], port, context=ssl.create_default_context(), timeout=20) as s:
                if creds.get("user"):
                    s.login(creds["user"], creds.get("password", ""))
                s.send_message(msg)
        else:
            with smtplib.SMTP(creds["host"], port, timeout=20) as s:
                if str(creds.get("tls", True)).lower() not in ("false", "0"):
                    s.starttls(context=ssl.create_default_context())
                if creds.get("user"):
                    s.login(creds["user"], creds.get("password", ""))
                s.send_message(msg)
    except (smtplib.SMTPException, OSError) as exc:
        raise NotifyError(f"Falha no envio de e-mail: {exc}") from exc


def send_telegram(creds: dict[str, Any], chat_id: str | None, text: str) -> None:
    token = creds.get("bot_token")
    if not token or not chat_id:
        raise NotifyError("Bot do Telegram ou chat_id não configurado.")
    chunks = [text[i: i + 3900] for i in range(0, len(text), 3900)] or [text]
    try:
        with httpx.Client(timeout=20) as client:
            for chunk in chunks:
                r = client.post(f"https://api.telegram.org/bot{token}/sendMessage",
                                json={"chat_id": chat_id, "text": chunk, "parse_mode": "HTML", "disable_web_page_preview": True})
                if r.status_code >= 400:
                    raise NotifyError(f"Telegram HTTP {r.status_code}: {r.json().get('description', '')}")
    except httpx.HTTPError as exc:
        raise NotifyError(f"Falha de rede no Telegram: {exc.__class__.__name__}") from exc


def _job_line(job: Job, match: JobMatch) -> str:
    parts = [f"{match.score}% · {job.title}"]
    if job.company_name:
        parts.append(job.company_name)
    if job.location:
        parts.append(job.location)
    return " — ".join(parts)


def notify_matches(db: Session, user_id: int, match_ids: list[int]) -> dict[str, int]:
    user = db.get(User, user_id)
    prefs = db.scalar(select(UserPreferences).where(UserPreferences.user_id == user_id))
    rules = rules_for(prefs)
    favorites = list(prefs.favorite_companies or []) if prefs else []
    channels = [c for c in rules.get("channels") or ["in_app"] if c in ("in_app", "email", "telegram")]
    stats = {"in_app": 0, "email": 0, "telegram": 0, "failed": 0}
    selected: list[tuple[JobMatch, Job]] = []
    for mid in match_ids:
        match = db.get(JobMatch, mid)
        if not match:
            continue
        job = db.get(Job, match.job_id)
        if job and should_notify(rules, match, job, favorites):
            selected.append((match, job))
    if not selected:
        return stats
    selected.sort(key=lambda mj: -mj[0].score)

    for channel in channels:
        fresh: list[tuple[JobMatch, Job]] = []
        for match, job in selected:
            exists = db.scalar(select(Notification.id).where(Notification.user_id == user_id, Notification.job_id == job.id, Notification.channel == channel))
            if not exists:
                fresh.append((match, job))
        if not fresh:
            continue
        rows = []
        for match, job in fresh:
            row = Notification(user_id=user_id, job_id=job.id, channel=channel, kind="new_job",
                               title=f"Nova vaga {match.score}%: {job.title}"[:255],
                               body=_job_line(job, match) + f"\n{job.url}", status="pending")
            db.add(row)
            rows.append(row)
        db.flush()
        try:
            if channel == "email":
                creds = get_credentials(db, user_id, "smtp")
                to = (prefs.notification_email if prefs else None) or user.email
                text = "Novas vagas compatíveis encontradas pelo JobFinder AI:\n\n" + "\n\n".join(
                    _job_line(j, m) + f"\n{j.url}" for m, j in fresh)
                items = "".join(
                    f"<li><b>{m.score}%</b> — <a href='{html.escape(j.url)}'>{html.escape(j.title)}</a>"
                    f"{' — ' + html.escape(j.company_name) if j.company_name else ''}{' — ' + html.escape(j.location) if j.location else ''}"
                    f"<br><small>Fonte: {html.escape(j.source_name)}</small></li>" for m, j in fresh)
                send_email(creds, to, f"JobFinder AI: {len(fresh)} nova(s) vaga(s) compatível(is)", text,
                           f"<h2>Novas vagas compatíveis</h2><ul>{items}</ul>")
            elif channel == "telegram":
                creds = get_credentials(db, user_id, "telegram")
                lines = [f"<b>JobFinder AI</b> — {len(fresh)} nova(s) vaga(s):"]
                for m, j in fresh[:25]:
                    lines.append(f"\n<b>{m.score}%</b> {html.escape(j.title)}" + (f" — {html.escape(j.company_name)}" if j.company_name else "")
                                 + f"\n<a href='{html.escape(j.url)}'>Abrir vaga</a> ({html.escape(j.source_name)})")
                send_telegram(creds, prefs.telegram_chat_id if prefs else None, "\n".join(lines))
            for row in rows:
                row.status = "sent"
            stats[channel] += len(rows)
        except NotifyError as exc:
            for row in rows:
                row.status, row.error = "failed", str(exc)[:500]
            stats["failed"] += len(rows)
            log.warning("Notificação %s falhou: %s", channel, exc)
    db.commit()
    return stats


def send_reminders(db: Session) -> int:
    """Lembretes de candidaturas vencidos."""
    from app.models import Application, ApplicationEvent

    now = datetime.now(timezone.utc)
    events = db.scalars(select(ApplicationEvent).where(ApplicationEvent.kind == "reminder", ApplicationEvent.done.is_(False),
                                                       ApplicationEvent.reminder_sent.is_(False), ApplicationEvent.due_at <= now)).all()
    sent = 0
    for ev in events:
        app_ = db.get(Application, ev.application_id)
        if not app_:
            continue
        job = db.get(Job, app_.job_id)
        db.add(Notification(user_id=app_.user_id, job_id=None, channel="in_app", kind="reminder", title=f"Lembrete: {ev.title}"[:255],
                            body=f"{job.title if job else ''} — {ev.details or ''}".strip(" —"), status="sent"))
        prefs = db.scalar(select(UserPreferences).where(UserPreferences.user_id == app_.user_id))
        if prefs and "telegram" in (rules_for(prefs).get("channels") or []):
            try:
                send_telegram(get_credentials(db, app_.user_id, "telegram"), prefs.telegram_chat_id, f"⏰ Lembrete: {html.escape(ev.title)}")
            except NotifyError:
                pass
        ev.reminder_sent = True
        sent += 1
    db.commit()
    return sent
