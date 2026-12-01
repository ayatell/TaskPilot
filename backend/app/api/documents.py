
import logging

from fastapi import (
    APIRouter,
    Depends,
    File,
    Form,
    HTTPException,
    Query,
    Response,
    UploadFile,
)
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.db.session import get_db
from app.models import Conversation, Document, User
from app.schemas import DocumentOut
from app.services import rag


logger = logging.getLogger(__name__)

router = APIRouter(
    prefix="/documents",
    tags=["documents"],
)

MAX_SIZE = 10 * 1024 * 1024  # 10 MB


# ---------- Upload document ----------

@router.post("", response_model=DocumentOut, status_code=201)
async def upload(
    file: UploadFile = File(...),
    conversation_id: int | None = Form(default=None),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    # Chat Room upload:
    # Verify that the conversation belongs to the current user.
    if conversation_id is not None:
        conv = db.scalar(
            select(Conversation).where(
                Conversation.id == conversation_id,
                Conversation.user_id == user.id,
            )
        )

        if not conv:
            raise HTTPException(
                status_code=404,
                detail="Conversation not found",
            )

    filename = file.filename or "document"

    # Standalone uploads are restricted to PDFs.
    if conversation_id is None:
        if not filename.lower().endswith(".pdf"):
            raise HTTPException(
                status_code=415,
                detail="Please upload a PDF document.",
            )

    data = await file.read(MAX_SIZE + 1)

    if not data:
        raise HTTPException(
            status_code=400,
            detail="Empty file",
        )

    if len(data) > MAX_SIZE:
        raise HTTPException(
            status_code=413,
            detail="File too large (max 10 MB)",
        )

    try:
        return rag.ingest(
            db=db,
            user_id=user.id,
            conversation_id=conversation_id,
            filename=filename,
            data=data,
        )

    except rag.DocumentLimitError as e:
        raise HTTPException(
            status_code=409,
            detail=str(e),
        )

    except rag.DocumentReadError as e:
        logger.warning("Unreadable document: %s", e)

        raise HTTPException(
            status_code=422,
            detail=(
                f"This file could not be read ({e}). "
                "Is it an encrypted, scanned or damaged PDF?"
            ),
        )

    except Exception:
        db.rollback()

        logger.exception("Document ingestion failed")

        raise HTTPException(
            status_code=500,
            detail="Document ingestion failed, check the server logs",
        )


# ---------- List documents ----------

@router.get("", response_model=list[DocumentOut])
def list_documents(
    conversation_id: int | None = Query(default=None),
    standalone: bool = Query(default=False),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    if standalone and conversation_id is not None:
        raise HTTPException(
            status_code=400,
            detail="Choose either a conversation or standalone documents.",
        )

    q = select(Document).where(
        Document.user_id == user.id
    )

    # Documents belonging to a specific conversation.
    if conversation_id is not None:
        q = q.where(
            Document.conversation_id == conversation_id
        )

    # Documents uploaded outside the Chat Room.
    elif standalone:
        q = q.where(
            Document.conversation_id.is_(None)
        )

    return db.scalars(
        q.order_by(Document.id.desc())
    ).all()


# ---------- Delete document ----------

@router.delete("/{doc_id}", status_code=204)
def delete_document(
    doc_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    doc = db.scalar(
        select(Document).where(
            Document.id == doc_id,
            Document.user_id == user.id,
        )
    )

    if not doc:
        raise HTTPException(
            status_code=404,
            detail="Document not found",
        )

    db.delete(doc)
    db.commit()

    return Response(status_code=204)
