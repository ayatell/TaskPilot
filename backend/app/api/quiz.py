
from fastapi import APIRouter, Depends, HTTPException
from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.db.session import get_db
from app.models import User, Task, Document
from app.schemas import QuizOut, QuizQuestion, QuizRequest
from app.services import llm, rag


router = APIRouter(
    prefix="/quiz",
    tags=["quiz"],
)


@router.post("/generate", response_model=QuizOut)
def generate(
    data: QuizRequest,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    topic = (data.topic or "").strip()
    context = ""

    document_ids = (
        list(dict.fromkeys(data.document_ids))
        if data.document_ids is not None
        else None
    )

    # ---------- Validate selected documents ----------

    if document_ids is not None:
        if not document_ids:
            raise HTTPException(
                status_code=422,
                detail="Select at least one document.",
            )

        query = select(Document.id).where(
            Document.user_id == user.id,
            Document.id.in_(document_ids),
        )

        # Quiz Room documents must not belong
        # to any chat conversation.
        if data.standalone:
            query = query.where(
                Document.conversation_id.is_(None)
            )

        valid_ids = set(db.scalars(query).all())

        if valid_ids != set(document_ids):
            raise HTTPException(
                status_code=404,
                detail=(
                    "One or more selected documents "
                    "are unavailable."
                ),
            )

    # ---------- Independent Quiz Room ----------

    if data.standalone:
        if not document_ids:
            raise HTTPException(
                status_code=422,
                detail="Upload and select a PDF first.",
            )

        if topic:
            context = rag.retrieve(
                db,
                user.id,
                topic,
                k=24,
                document_ids=document_ids,
            )

        else:
            context = rag.sample(
                db,
                user.id,
                document_ids=document_ids,
                k=min(80, max(16, data.count * 2)),
            )

        if not context.strip():
            raise HTTPException(
                status_code=422,
                detail=(
                    "The selected PDF does not contain "
                    "enough readable study material."
                ),
            )

    # ---------- Existing task-based quizzes ----------

    elif data.from_tasks:
        tasks = db.scalars(
            select(Task)
            .where(
                Task.user_id == user.id,
                Task.status != "done",
            )
            .order_by(Task.due_date)
            .limit(20)
        ).all()

        context = "\n".join(
            f"- {task.title} "
            f"({task.subject or 'general'}) "
            f"{task.description or ''}"
            for task in tasks
        )

        if not context:
            raise HTTPException(
                status_code=422,
                detail="Add tasks to your to-do list first.",
            )

    # ---------- Existing topic-based quizzes ----------

    elif topic:
        context = rag.retrieve(
            db,
            user.id,
            topic,
            k=12,
            document_ids=document_ids,
        )

    # ---------- Existing document-based quizzes ----------

    else:
        context = rag.sample(
            db,
            user.id,
            document_ids=document_ids,
        )

        if not context:
            raise HTTPException(
                status_code=422,
                detail="Upload a document first.",
            )

    # Explicit document selection must never
    # silently fall back to general knowledge.
    strict_context = (
        data.standalone
        or document_ids is not None
    )

    if strict_context and not context.strip():
        raise HTTPException(
            status_code=422,
            detail="No readable content found in the selected documents.",
        )

    # ---------- Generate quiz ----------

    try:
        raw = llm.ask_quiz(
            context=context,
            lang=user.lang or "fr",
            count=data.count,
            topic=topic or None,
            strict_context=strict_context,
        )

    except llm.LLMUnavailable as exc:
        raise HTTPException(
            status_code=503,
            detail=f"The assistant is temporarily unavailable: {exc}",
        ) from exc

    # ---------- Validate LLM response ----------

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
    seen_questions = set()

    for question in raw_questions:
        try:
            validated = QuizQuestion.model_validate(
                question
            )

            normalized = " ".join(
                validated.question.casefold().split()
            )

            if normalized in seen_questions:
                continue

            seen_questions.add(normalized)
            questions.append(validated)

        except ValidationError:
            continue

    if len(questions) < data.count:
        raise HTTPException(
            status_code=502,
            detail=(
                f"The assistant generated only "
                f"{len(questions)} valid questions "
                f"out of {data.count}. "
                "Please try again or select fewer questions."
            ),
        )

    questions = questions[:data.count]

    title = str(
        raw.get("title") or "Quiz"
    ).strip()[:200]

    return QuizOut(
        title=title or "Quiz",
        questions=questions,
    )
