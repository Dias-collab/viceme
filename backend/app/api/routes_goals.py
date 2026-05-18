from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.db.repository import save_goal
from app.db.session import get_db
from app.schemas.goal import Goal

router = APIRouter(prefix="/goals", tags=["goals"])


@router.post("")
def create_goal(goal: Goal, db: Session = Depends(get_db)) -> dict:
    record = save_goal(db, goal)
    return {"status": "saved", "id": record.id, "goal": goal.model_dump(mode="json")}
