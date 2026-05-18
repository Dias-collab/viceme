from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.db.repository import save_profile
from app.db.session import get_db
from app.schemas.profile import UserProfile

router = APIRouter(prefix="/profile", tags=["profile"])


@router.post("")
def create_profile(profile: UserProfile, db: Session = Depends(get_db)) -> dict:
    record = save_profile(db, profile)
    return {"status": "saved", "id": record.id, "profile": profile.model_dump(mode="json")}
