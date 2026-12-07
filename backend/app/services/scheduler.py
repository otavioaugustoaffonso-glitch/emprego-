"""Cálculo da próxima execução de cada perfil de busca."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.models import SearchProfile, User

ALLOWED_INTERVALS = {30, 60, 120, 180, 360, 720, 1440}


def compute_next_run(sp: SearchProfile, now: datetime | None = None, tz_name: str = "America/Sao_Paulo") -> datetime | None:
    now = now or datetime.now(timezone.utc)
    if sp.is_active is False or sp.schedule_type == "manual":
        return None
    if sp.schedule_type == "times" and sp.schedule_times:
        tz = ZoneInfo(tz_name or "America/Sao_Paulo")
        local_now = now.astimezone(tz)
        candidates = []
        for day in range(0, 2):
            d = (local_now + timedelta(days=day)).date()
            for t in sp.schedule_times:
                try:
                    hh, mm = [int(x) for x in t.split(":")[:2]]
                except ValueError:
                    continue
                dt = datetime(d.year, d.month, d.day, hh, mm, tzinfo=tz)
                if dt > local_now:
                    candidates.append(dt)
        return min(candidates).astimezone(timezone.utc) if candidates else None
    minutes = sp.interval_minutes if sp.interval_minutes and sp.interval_minutes >= 30 else 360
    base = sp.last_run_at or now
    nxt = base + timedelta(minutes=minutes)
    return nxt if nxt > now else now + timedelta(minutes=1)


def claim_due_profiles(db: Session, now: datetime | None = None, limit: int | None = None) -> list[int]:
    """Seleciona perfis vencidos e reserva-os (move next_run_at) para evitar execução dupla."""
    now = now or datetime.now(timezone.utc)
    due = db.scalars(
        select(SearchProfile).where(SearchProfile.is_active.is_(True), SearchProfile.next_run_at.is_not(None), SearchProfile.next_run_at <= now)
        .order_by(SearchProfile.next_run_at).limit(limit)
    ).all()
    claimed = []
    for sp in due:
        user = db.get(User, sp.user_id)
        if not user or not user.is_active:
            continue
        sp_next = compute_next_run(sp, now + timedelta(seconds=1), user.timezone) if sp.schedule_type == "times" else now + timedelta(minutes=sp.interval_minutes or 360)
        res = db.execute(
            update(SearchProfile).where(SearchProfile.id == sp.id, SearchProfile.next_run_at == sp.next_run_at).values(next_run_at=sp_next)
        )
        if res.rowcount:
            claimed.append(sp.id)
    db.commit()
    return claimed
