"""Dashboard, relatórios, notificações e LGPD."""
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.api.deps import COOKIE_NAME, get_current_user
from app.core.security import verify_password
from app.db.session import get_db
from app.models import (
    Application,
    ApplicationEvent,
    Job,
    JobMatch,
    Notification,
    ProfessionalProfile,
    Resume,
    SearchHistory,
    SearchProfile,
    User,
    UserPreferences,
)
from app.schemas import DeleteAccountIn
from app.services.reports import dashboard, weekly_report

router = APIRouter(prefix="/api", tags=["painel"])


@router.get("/health")
def health():
    return {"status": "ok", "time": datetime.now(timezone.utc).isoformat()}


@router.get("/dashboard")
def get_dashboard(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    data = dashboard(db, user.id)
    rows = db.execute(select(JobMatch, Job).join(Job, Job.id == JobMatch.job_id)
                      .where(JobMatch.user_id == user.id, JobMatch.excluded.is_(False), Job.status == "active")
                      .order_by(JobMatch.score.desc(), JobMatch.created_at.desc()).limit(6)).all()
    from app.api.routes.jobs import job_out

    data["top_matches"] = [job_out(j, m) for m, j in rows]
    data["has_profile"] = db.scalar(select(ProfessionalProfile.id).where(ProfessionalProfile.user_id == user.id)) is not None
    return data


@router.get("/reports/weekly")
def get_weekly(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return weekly_report(db, user.id)


@router.get("/notifications")
def list_notifications(unread: bool = False, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    q = select(Notification).where(Notification.user_id == user.id, Notification.channel == "in_app")
    if unread:
        q = q.where(Notification.read_at.is_(None))
    rows = db.scalars(q.order_by(Notification.created_at.desc()).limit(100)).all()
    log = db.scalars(select(Notification).where(Notification.user_id == user.id, Notification.channel != "in_app")
                     .order_by(Notification.created_at.desc()).limit(30)).all()
    return {
        "items": [{"id": n.id, "job_id": n.job_id, "kind": n.kind, "title": n.title, "body": n.body, "read": n.read_at is not None,
                   "created_at": n.created_at} for n in rows],
        "delivery_log": [{"id": n.id, "channel": n.channel, "title": n.title, "status": n.status, "error": n.error, "created_at": n.created_at} for n in log],
    }


@router.post("/notifications/{nid}/read")
def read_notification(nid: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    n = db.get(Notification, nid)
    if not n or n.user_id != user.id:
        raise HTTPException(404, "Notificação não encontrada")
    n.read_at = datetime.now(timezone.utc)
    db.commit()
    return {"ok": True}


@router.post("/notifications/read-all")
def read_all(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    db.execute(update(Notification).where(Notification.user_id == user.id, Notification.read_at.is_(None)).values(read_at=datetime.now(timezone.utc)))
    db.commit()
    return {"ok": True}


# ------------------------------------------------------------------ LGPD
@router.get("/privacy/export")
def export_my_data(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Portabilidade (LGPD art. 18, V): todos os dados pessoais do titular em JSON."""
    def rows(model, *where):
        return [{c.name: getattr(r, c.name) for c in model.__table__.columns} for r in db.scalars(select(model).where(*where)).all()]

    apps = rows(Application, Application.user_id == user.id)
    data = {
        "user": {"id": user.id, "name": user.name, "email": user.email, "created_at": user.created_at, "consent_at": user.consent_at},
        "preferences": rows(UserPreferences, UserPreferences.user_id == user.id),
        "professional_profile": rows(ProfessionalProfile, ProfessionalProfile.user_id == user.id),
        "resumes": rows(Resume, Resume.user_id == user.id),
        "search_profiles": rows(SearchProfile, SearchProfile.user_id == user.id),
        "search_history": rows(SearchHistory, SearchHistory.user_id == user.id),
        "job_matches": rows(JobMatch, JobMatch.user_id == user.id),
        "applications": apps,
        "application_events": rows(ApplicationEvent, ApplicationEvent.application_id.in_([a["id"] for a in apps] or [0])),
        "notifications": rows(Notification, Notification.user_id == user.id),
        "note": "Credenciais de integrações não são exportadas por segurança.",
    }
    import json

    return Response(json.dumps(data, default=str, ensure_ascii=False, indent=2), media_type="application/json",
                    headers={"Content-Disposition": 'attachment; filename="meus-dados-jobfinder.json"'})


@router.delete("/privacy/account")
def delete_account(data: DeleteAccountIn, response: Response, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Eliminação (LGPD art. 18, VI): remove o usuário e todos os dados vinculados (cascade)."""
    if not verify_password(data.password, user.password_hash):
        raise HTTPException(400, "Senha incorreta.")
    db.delete(user)
    db.commit()
    response.delete_cookie(COOKIE_NAME, path="/")
    return {"ok": True}
