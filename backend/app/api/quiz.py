from fastapi import APIRouter, Depends, HTTPException
from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.db.session import get_db
from app.models import User, Task
from app.schemas import QuizOut, QuizQuestion, QuizRequest
from app.services import llm, rag


router = APIRouter(prefix="/quiz", tags=["quiz"])


@router.post("/generate", response_model=QuizOut)
def generate(
    data: QuizRequest,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    topic = (data.topic or "").strip()
    context = ""

    if data.from_tasks:
        tasks = db.scalars(
            select(Task)
            .where(Task.user_id == user.id, Task.status != "done")
            .order_by(Task.due_date)
            .limit(20)
        ).all()

        context = "\n".join(
            f"- {task.title} ({task.subject or 'general'}) {task.description or ''}"
            for task in tasks
        )

        if not context:
            raise HTTPException(
                status_code=422,
                detail="Add tasks to your to-do list first.",
            )

    elif topic:
        # only the chunks closest to the requested topic (may be empty: general knowledge)
        context = rag.retrieve(
            db, user.id, topic, k=12, document_ids=data.document_ids
        )

    else:
        context = rag.sample(db, user.id, data.document_ids)

        if not context:
            raise HTTPException(
                status_code=422,
                detail="Upload a document first.",
            )

    try:
        raw = llm.ask_quiz(
            context,
            user.lang or "fr",
            data.count,
            topic or None,
        )

    except llm.LLMUnavailable as exc:
        raise HTTPException(
            status_code=503,
            detail=f"The assistant is temporarily unavailable: {exc}",
        ) from exc

    if not isinstance(raw, dict):
        raise HTTPException(
            status_code=502,
            detail="The assistant returned an invalid response.",
        )

    raw_questions = raw.get("questions")

    if not isinstance(raw_questions, list):
        raise HTTPException(
            status_code=502,
            detail="The assistant did not return a valid question list.",
        )

    questions = []

    for question in raw_questions:
        try:
            questions.append(QuizQuestion.model_validate(question))
        except ValidationError:
            continue  # ignore malformed questions

    if len(questions) < data.count:
        raise HTTPException(
            status_code=502,
            detail=(
                f"The assistant generated only {len(questions)} "
                f"valid questions out of {data.count}. "
                "Please try again."
            ),
        )

    questions = questions[: data.count]
    title = str(raw.get("title") or "Quiz").strip()[:200]

    return QuizOut(title=title or "Quiz", questions=questions)