from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.db.repository import save_feedback
from app.db.session import get_db
from app.schemas.feedback import Feedback

router = APIRouter(prefix="/feedback", tags=["feedback"])


@router.post("")
def submit_feedback(feedback: Feedback, db: Session = Depends(get_db)) -> dict:
    record = save_feedback(db, feedback)
    return {"status": "saved", "id": record.id, "feedback": feedback.model_dump(mode="json")}
