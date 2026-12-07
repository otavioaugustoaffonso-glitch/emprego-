"""Dashboard, relatório semanal e exportações (CSV / Excel)."""
from __future__ import annotations

import csv
import io
from collections import Counter
from datetime import datetime, timedelta, timezone
from typing import Any

from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import Application, Job, JobMatch, Notification, SearchHistory, SearchProfile, User, UserPreferences

MODE_LABEL = {"remote": "Remoto", "hybrid": "Híbrido", "onsite": "Presencial", None: "Não informado"}


def dashboard(db: Session, user_id: int) -> dict[str, Any]:
    rows = db.execute(
        select(JobMatch, Job).join(Job, Job.id == JobMatch.job_id).where(JobMatch.user_id == user_id, JobMatch.excluded.is_(False))
    ).all()
    active = [(m, j) for m, j in rows if j.status != "expired"]
    week = datetime.now(timezone.utc) - timedelta(days=7)
    modes = Counter(j.work_mode for _, j in active)
    sources = Counter(j.source_name for _, j in active)
    buckets = Counter(min(m.score // 10 * 10, 90) for m, _ in active)
    last = db.scalar(select(SearchHistory).where(SearchHistory.user_id == user_id).order_by(SearchHistory.started_at.desc()))
    nxt = db.scalar(select(func.min(SearchProfile.next_run_at)).where(SearchProfile.user_id == user_id, SearchProfile.is_active.is_(True)))
    per_day: Counter = Counter()
    for m, _ in active:
        created = m.created_at if m.created_at.tzinfo else m.created_at.replace(tzinfo=timezone.utc)
        if created >= datetime.now(timezone.utc) - timedelta(days=14):
            per_day[created.date().isoformat()] += 1
    return {
        "total_jobs": len(active),
        "new_jobs": sum(1 for m, _ in active if m.is_new),
        "new_this_week": sum(1 for m, _ in active if (m.created_at if m.created_at.tzinfo else m.created_at.replace(tzinfo=timezone.utc)) >= week),
        "compatible_jobs": sum(1 for m, _ in active if m.score >= 60),
        "above_80": sum(1 for m, _ in active if m.score >= 80),
        "companies": len({(j.company_name or "").lower() for _, j in active if j.company_name}),
        "remote": modes.get("remote", 0), "onsite": modes.get("onsite", 0), "hybrid": modes.get("hybrid", 0),
        "mode_unknown": modes.get(None, 0),
        "expired": sum(1 for _, j in rows if j.status == "expired"),
        "last_update": last.started_at.isoformat() if last else None,
        "last_status": last.status if last else None,
        "next_run": nxt.isoformat() if nxt else None,
        "by_source": [{"name": k, "value": v} for k, v in sources.most_common(12)],
        "by_mode": [{"name": MODE_LABEL.get(k, k), "value": v} for k, v in modes.most_common()],
        "score_distribution": [{"range": f"{b}-{b + 9 if b < 90 else 100}", "value": buckets.get(b, 0)} for b in range(0, 100, 10)],
        "per_day": [{"date": d, "value": per_day[d]} for d in sorted(per_day)],
        "applications": dict(Counter(a.status for a in db.scalars(select(Application).where(Application.user_id == user_id)).all())),
        "unread_notifications": db.scalar(select(func.count(Notification.id)).where(Notification.user_id == user_id,
                                                                                     Notification.channel == "in_app", Notification.read_at.is_(None))) or 0,
    }


def weekly_report(db: Session, user_id: int) -> dict[str, Any]:
    since = datetime.now(timezone.utc) - timedelta(days=7)
    rows = db.execute(
        select(JobMatch, Job).join(Job, Job.id == JobMatch.job_id)
        .where(JobMatch.user_id == user_id, JobMatch.created_at >= since, JobMatch.excluded.is_(False)).order_by(JobMatch.score.desc())
    ).all()
    runs = db.scalars(select(SearchHistory).where(SearchHistory.user_id == user_id, SearchHistory.started_at >= since)).all()
    apps = db.scalars(select(Application).where(Application.user_id == user_id, Application.updated_at >= since)).all()
    companies = Counter(j.company_name for _, j in rows if j.company_name)
    return {
        "period_start": since.isoformat(), "period_end": datetime.now(timezone.utc).isoformat(),
        "new_jobs": len(rows), "above_80": sum(1 for m, _ in rows if m.score >= 80), "above_70": sum(1 for m, _ in rows if m.score >= 70),
        "searches": len(runs), "searches_failed": sum(1 for r in runs if r.status == "failed"),
        "top_jobs": [{"id": j.id, "title": j.title, "company": j.company_name, "score": m.score, "url": j.url, "source": j.source_name}
                     for m, j in rows[:10]],
        "top_companies": [{"name": k, "value": v} for k, v in companies.most_common(8)],
        "applications_updated": [{"job_id": a.job_id, "status": a.status} for a in apps],
        "by_source": [{"name": k, "value": v} for k, v in Counter(j.source_name for _, j in rows).most_common()],
    }


def send_weekly_reports(db: Session) -> int:
    from app.services.credentials import get_credentials
    from app.services.notifier import NotifyError, send_email

    sent = 0
    for user in db.scalars(select(User).where(User.is_active.is_(True))).all():
        prefs = db.scalar(select(UserPreferences).where(UserPreferences.user_id == user.id))
        if prefs and not prefs.weekly_report_enabled:
            continue
        r = weekly_report(db, user.id)
        body = (f"Últimos 7 dias: {r['new_jobs']} novas vagas, {r['above_80']} acima de 80%, {r['searches']} pesquisas.\n\n"
                + "\n".join(f"{j['score']}% — {j['title']} — {j['company'] or 'empresa não informada'}\n{j['url']}" for j in r["top_jobs"]))
        db.add(Notification(user_id=user.id, channel="in_app", kind="weekly_report", title="Relatório semanal de vagas", body=body, status="sent"))
        channels = ((prefs.notification_rules or {}).get("channels") if prefs else None) or []
        if "email" in channels:
            try:
                send_email(get_credentials(db, user.id, "smtp"), (prefs.notification_email if prefs else None) or user.email,
                           "JobFinder AI — Relatório semanal", body)
            except NotifyError:
                pass
        sent += 1
    db.commit()
    return sent


EXPORT_COLUMNS = [
    ("score", "Compatibilidade (%)"), ("title", "Vaga"), ("company", "Empresa"), ("location", "Localização"), ("work_mode", "Modalidade"),
    ("salary", "Salário"), ("posted_at", "Publicada em"), ("discovered_at", "Descoberta em"), ("source", "Fonte"), ("via", "Plataforma"),
    ("status", "Situação da vaga"), ("application_status", "Minha etapa"), ("url", "Link original"),
]


def export_rows(db: Session, user_id: int, job_ids: list[int] | None = None) -> list[dict[str, Any]]:
    q = select(JobMatch, Job).join(Job, Job.id == JobMatch.job_id).where(JobMatch.user_id == user_id, JobMatch.excluded.is_(False))
    if job_ids:
        q = q.where(Job.id.in_(job_ids))
    out = []
    for m, j in db.execute(q.order_by(JobMatch.score.desc())).all():
        out.append({
            "score": m.score, "title": j.title, "company": j.company_name or "Não informado", "location": j.location or "Não informado",
            "work_mode": MODE_LABEL.get(j.work_mode, j.work_mode), "salary": j.salary_text or "Não informado",
            "posted_at": j.posted_at.strftime("%d/%m/%Y") if j.posted_at else "Não informada",
            "discovered_at": j.discovered_at.strftime("%d/%m/%Y %H:%M"), "source": j.source_name, "via": j.via or "",
            "status": {"active": "Ativa", "expired": "Encerrada", "unknown": "Possivelmente expirada"}.get(j.status, j.status),
            "application_status": m.status, "url": j.url,
        })
    return out


def to_csv(rows: list[dict[str, Any]]) -> bytes:
    buf = io.StringIO()
    writer = csv.writer(buf, delimiter=";")
    writer.writerow([label for _, label in EXPORT_COLUMNS])
    for r in rows:
        writer.writerow([r[k] for k, _ in EXPORT_COLUMNS])
    return ("﻿" + buf.getvalue()).encode("utf-8")


def to_xlsx(rows: list[dict[str, Any]]) -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.title = "Vagas"
    ws.append([label for _, label in EXPORT_COLUMNS])
    for cell in ws[1]:
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor="4F46E5")
    for r in rows:
        ws.append([r[k] for k, _ in EXPORT_COLUMNS])
        link = ws.cell(row=ws.max_row, column=len(EXPORT_COLUMNS))
        link.hyperlink = r["url"]
        link.style = "Hyperlink"
    widths = [14, 45, 28, 26, 14, 22, 14, 18, 26, 18, 18, 22, 60]
    for i, w in enumerate(widths, start=1):
        ws.column_dimensions[chr(64 + i)].width = w
    ws.freeze_panes = "A2"
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()
