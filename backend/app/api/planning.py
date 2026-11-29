from dataclasses import asdict

from fastapi import APIRouter, Depends
from fastapi.encoders import jsonable_encoder
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.db.session import get_db
from app.models import SavedPlan, Task, User
from app.schemas import PlanOut, PlanRequest
from app.services import bandit, planner

router = APIRouter(prefix="/planning", tags=["planning"])


def _active_task_ids(db: Session, user_id: int) -> set[int]:
    return set(
        db.scalars(
            select(Task.id).where(Task.user_id == user_id, Task.status != "done")
        ).all()
    )


def _get_saved(db: Session, user_id: int) -> SavedPlan | None:
    # always filter by user_id (never db.get by primary key)
    return db.scalar(select(SavedPlan).where(SavedPlan.user_id == user_id))


def save_plan(db: Session, user_id: int, data: dict) -> dict:
    payload = jsonable_encoder(data)
    saved = _get_saved(db, user_id)

    if saved is None:
        db.add(SavedPlan(user_id=user_id, data=payload))
    else:
        saved.data = payload

    db.commit()
    return payload


@router.get("/saved", response_model=PlanOut)
def get_saved_plan(
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    saved = _get_saved(db, user.id)
    if saved is None:
        return {"blocks": [], "unscheduled": [], "warnings": []}

    active = _active_task_ids(db, user.id)
    data = saved.data or {}

    return {
        "blocks": [b for b in data.get("blocks", []) if b["task_id"] in active],
        "unscheduled": [i for i in data.get("unscheduled", []) if i in active],
        "warnings": data.get("warnings", []),
    }


@router.put("/saved", response_model=PlanOut)
def update_saved_plan(
    data: PlanOut,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    active = _active_task_ids(db, user.id)

    payload = {
        "blocks": [
            b.model_dump(mode="json") for b in data.blocks if b.task_id in active
        ],
        "unscheduled": [i for i in data.unscheduled if i in active],
        "warnings": data.warnings,
    }
    return save_plan(db, user.id, payload)


@router.post("/generate", response_model=PlanOut)
def generate(
    data: PlanRequest,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    tasks = db.scalars(
        select(Task).where(Task.user_id == user.id, Task.status != "done")
    ).all()

    arm_by_subject: dict[str, int] = {}
    plan_tasks = []

    for t in tasks:
        subject = t.subject or ""
        if subject not in arm_by_subject:
            arm_by_subject[subject] = bandit.choose_arm(db, user.id, subject)
        arm = arm_by_subject[subject]

        t.bandit_arm = arm  # remembered for the feedback step (committed in save_plan)
        minutes = max(1, round(t.estimated_minutes * bandit.ARMS[arm]))
        plan_tasks.append(
            planner.PlanTask(t.id, t.title, t.due_date, t.priority, minutes)
        )

    result = planner.generate_plan(plan_tasks, data.availability)

    payload = {
        "blocks": [asdict(b) for b in result.blocks],
        "unscheduled": result.unscheduled,
        "warnings": result.warnings,
    }
    return save_plan(db, user.id, payload)