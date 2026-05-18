from datetime import UTC, datetime

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.orm import Session

from app.db.repository import save_trace
from app.db.session import get_db
from app.orchestrator.graph import run_goal_planning_graph
from app.schemas.agent import AgentTrace
from app.schemas.goal import Goal
from app.safety.rate_limit import InMemoryRateLimiter

router = APIRouter(prefix="/plans", tags=["plans"])
generate_plan_limiter = InMemoryRateLimiter(max_requests=20, window_seconds=60)


@router.post("/generate")
def generate_plan(goal: Goal, request: Request, db: Session = Depends(get_db)) -> dict:
    key = request.headers.get("x-user-id") or (request.client.host if request.client else "unknown")
    if not generate_plan_limiter.allow(key):
        raise HTTPException(status_code=429, detail="generate_plan rate limit exceeded")
    traces = run_goal_planning_graph({"goal": goal.model_dump(mode="json")})
    trace_ids = []
    for trace in traces:
        record = save_trace(
            db,
            AgentTrace(
                agent_name=trace["name"],
                input_summary=goal.title,
                output_summary=trace["output"],
                created_at=datetime.now(UTC),
            ),
        )
        trace_ids.append(record.id)
    return {"goal": goal.title, "agent_traces": traces}
