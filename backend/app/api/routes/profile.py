from fastapi import APIRouter, BackgroundTasks, Depends, File, HTTPException, UploadFile
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.db.session import SessionLocal, get_db
from app.models import ProfessionalProfile, Resume, User
from app.schemas import ProfileIn, ProfileOut
from app.services.credentials import get_credentials
from app.services.llm.client import LLMClient, LLMError
from app.services.matching.service import rescore_user
from app.services.resume_parser import ResumeError, extract_text, merge_parsed, parse_rules, parse_with_ai

router = APIRouter(prefix="/api", tags=["perfil"])


def _rescore_bg(user_id: int) -> None:
    with SessionLocal() as db:
        rescore_user(db, user_id)


@router.get("/profile", response_model=ProfileOut)
def get_profile(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    prof = db.scalar(select(ProfessionalProfile).where(ProfessionalProfile.user_id == user.id))
    if prof is None:
        return ProfileOut(full_name=user.name)
    return prof


@router.put("/profile", response_model=ProfileOut)
def save_profile(data: ProfileIn, background: BackgroundTasks, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    prof = db.scalar(select(ProfessionalProfile).where(ProfessionalProfile.user_id == user.id))
    if prof is None:
        prof = ProfessionalProfile(user_id=user.id)
        db.add(prof)
    values = data.model_dump()
    values["languages"] = [l for l in values["languages"]]
    for k, v in values.items():
        setattr(prof, k, v)
    db.commit()
    background.add_task(_rescore_bg, user.id)
    return prof


@router.post("/resumes")
async def upload_resume(file: UploadFile = File(...), user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    name = file.filename or "curriculo"
    if not name.lower().endswith((".pdf", ".docx")):
        raise HTTPException(415, "Envie um arquivo PDF ou DOCX.")
    content = await file.read(8 * 1024 * 1024 + 1)
    try:
        text = extract_text(name, content)
    except ResumeError as exc:
        raise HTTPException(422, str(exc))
    parsed = parse_rules(text)
    parser, ai_error = "rules", None
    client = LLMClient.from_credentials(get_credentials(db, user.id, "ai"))
    if client:
        try:
            parsed = merge_parsed(parsed, parse_with_ai(client, text))
            parser = "ai"
        except LLMError as exc:
            ai_error = str(exc)
    parsed.pop("_known_skill_count", None)
    db.execute(update(Resume).where(Resume.user_id == user.id).values(is_primary=False))
    resume = Resume(user_id=user.id, filename=name[:255], content_type=file.content_type or "", text=text, parsed=parsed, parser=parser, is_primary=True)
    db.add(resume)
    db.commit()
    return {"id": resume.id, "filename": resume.filename, "parser": parser, "ai_error": ai_error, "parsed": parsed,
            "text_preview": text[:1500], "chars": len(text)}


@router.get("/resumes")
def list_resumes(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rows = db.scalars(select(Resume).where(Resume.user_id == user.id).order_by(Resume.created_at.desc())).all()
    return [{"id": r.id, "filename": r.filename, "parser": r.parser, "is_primary": r.is_primary, "created_at": r.created_at, "parsed": r.parsed}
            for r in rows]


@router.delete("/resumes/{resume_id}")
def delete_resume(resume_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    r = db.get(Resume, resume_id)
    if not r or r.user_id != user.id:
        raise HTTPException(404, "Currículo não encontrado")
    db.delete(r)
    db.commit()
    return {"ok": True}
