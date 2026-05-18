from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.db.repository import save_life_schedule
from app.db.session import get_db
from app.schemas.life_schedule import LifeSchedule

router = APIRouter(prefix="/life-schedule", tags=["life-schedule"])


@router.post("")
def upsert_schedule(schedule: LifeSchedule, db: Session = Depends(get_db)) -> dict:
    record = save_life_schedule(db, schedule)
    return {"status": "saved", "id": record.id, "schedule": schedule.model_dump(mode="json")}
