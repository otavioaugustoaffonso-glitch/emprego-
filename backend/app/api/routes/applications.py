"""Gerenciamento de candidaturas (kanban, observações, contatos, etapas, lembretes).

O sistema NUNCA se candidata a vagas: o status "candidatura_realizada" é apenas o
registro feito pelo próprio usuário depois de se candidatar no site original.
"""
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.db.session import get_db
from app.models import Application, ApplicationEvent, Job, JobMatch, User
from app.schemas import APPLICATION_STATUSES, ApplicationIn, EventIn, EventPatch

router = APIRouter(prefix="/api/applications", tags=["candidaturas"])
STATUS_LABELS = {
    "encontrada": "Encontrada", "interessante": "Interessante", "quero_candidatar": "Quero me candidatar",
    "candidatura_realizada": "Candidatura realizada", "entrevista": "Entrevista", "aprovado": "Aprovado",
    "reprovado": "Reprovado", "descartado": "Descartado",
}


def set_status(db: Session, user_id: int, job_id: int, status: str, confirm: bool = False) -> Application:
    if status not in APPLICATION_STATUSES:
        raise HTTPException(422, "Status inválido")
    app_ = db.scalar(select(Application).where(Application.user_id == user_id, Application.job_id == job_id))
    if app_ is None:
        app_ = Application(user_id=user_id, job_id=job_id, status="encontrada", contacts=[])
        db.add(app_)
        db.flush()
    if app_.status != status:
        db.add(ApplicationEvent(application_id=app_.id, kind="status", title=f"{STATUS_LABELS[app_.status]} → {STATUS_LABELS[status]}"))
        app_.status = status
        if status == "candidatura_realizada" and not app_.applied_at:
            app_.applied_at = datetime.now(timezone.utc)
    match = db.scalar(select(JobMatch).where(JobMatch.user_id == user_id, JobMatch.job_id == job_id))
    if match:
        match.status = status
    return app_


def _out(db: Session, a: Application, events: bool = False) -> dict:
    job = db.get(Job, a.job_id)
    match = db.scalar(select(JobMatch).where(JobMatch.user_id == a.user_id, JobMatch.job_id == a.job_id))
    d = {"id": a.id, "job_id": a.job_id, "status": a.status, "status_label": STATUS_LABELS.get(a.status), "notes": a.notes,
         "applied_at": a.applied_at, "contacts": a.contacts or [], "updated_at": a.updated_at, "created_at": a.created_at,
         "job": {"title": job.title, "company": job.company_name, "location": job.location, "url": job.url, "source": job.source_name,
                 "work_mode": job.work_mode, "status": job.status} if job else None,
         "score": match.score if match else None}
    if events:
        evs = db.scalars(select(ApplicationEvent).where(ApplicationEvent.application_id == a.id).order_by(ApplicationEvent.created_at.desc())).all()
        d["events"] = [{"id": e.id, "kind": e.kind, "title": e.title, "details": e.details, "due_at": e.due_at, "done": e.done,
                        "created_at": e.created_at} for e in evs]
    return d


@router.get("/statuses")
def statuses():
    return [{"key": k, "label": v} for k, v in STATUS_LABELS.items()]


@router.get("")
def list_apps(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rows = db.scalars(select(Application).where(Application.user_id == user.id).order_by(Application.updated_at.desc())).all()
    return [_out(db, a) for a in rows]


@router.get("/reminders")
def upcoming_reminders(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rows = db.execute(select(ApplicationEvent, Application).join(Application, Application.id == ApplicationEvent.application_id)
                      .where(Application.user_id == user.id, ApplicationEvent.kind == "reminder", ApplicationEvent.done.is_(False))
                      .order_by(ApplicationEvent.due_at.asc().nullslast())).all()
    return [{"id": e.id, "title": e.title, "due_at": e.due_at, "application_id": a.id, "job_id": a.job_id} for e, a in rows]


@router.put("/by-job/{job_id}")
def upsert_for_job(job_id: int, data: ApplicationIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    if not db.scalar(select(JobMatch.id).where(JobMatch.user_id == user.id, JobMatch.job_id == job_id)):
        raise HTTPException(404, "Vaga não encontrada")
    app_ = set_status(db, user.id, job_id, data.status or "interessante")
    if data.notes is not None:
        app_.notes = data.notes
    if data.applied_at is not None:
        app_.applied_at = data.applied_at
    if data.contacts is not None:
        app_.contacts = [{k: str(v)[:300] for k, v in c.items()} for c in data.contacts[:30]]
    db.commit()
    return _out(db, app_, events=True)


def _own(db: Session, user: User, app_id: int) -> Application:
    a = db.get(Application, app_id)
    if not a or a.user_id != user.id:
        raise HTTPException(404, "Candidatura não encontrada")
    return a


@router.get("/{app_id}")
def get_app(app_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return _out(db, _own(db, user, app_id), events=True)


@router.post("/{app_id}/events")
def add_event(app_id: int, data: EventIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    a = _own(db, user, app_id)
    if data.kind == "reminder" and not data.due_at:
        raise HTTPException(422, "Lembretes precisam de data.")
    db.add(ApplicationEvent(application_id=a.id, kind=data.kind, title=data.title, details=data.details, due_at=data.due_at))
    a.updated_at = datetime.now(timezone.utc)
    db.commit()
    return _out(db, a, events=True)


@router.patch("/{app_id}/events/{event_id}")
def patch_event(app_id: int, event_id: int, data: EventPatch, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    a = _own(db, user, app_id)
    ev = db.get(ApplicationEvent, event_id)
    if not ev or ev.application_id != a.id:
        raise HTTPException(404, "Evento não encontrado")
    for k, v in data.model_dump(exclude_none=True).items():
        setattr(ev, k, v)
    db.commit()
    return _out(db, a, events=True)


@router.delete("/{app_id}/events/{event_id}")
def delete_event(app_id: int, event_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    a = _own(db, user, app_id)
    ev = db.get(ApplicationEvent, event_id)
    if ev and ev.application_id == a.id:
        db.delete(ev)
        db.commit()
    return _out(db, a, events=True)
