
import io
import logging

from pypdf import PdfReader
from pypdf.errors import PyPdfError
from sqlalchemy import func, select
from sqlalchemy.orm import Session, defer

from app.models import Chunk, Document


logger = logging.getLogger(__name__)

MODEL_NAME = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"

CHUNK_SIZE = 700
CHUNK_OVERLAP = 100

MAX_DOCUMENTS = 10
MAX_STANDALONE_DOCUMENTS = 10
MAX_CHUNKS = 400

_model = None


class DocumentReadError(Exception):
    """Unreadable, encrypted or scanned document."""


class DocumentLimitError(Exception):
    """Maximum number of documents reached."""


# ---------- Embeddings ----------

# ---------- Embeddings ----------

def _get_model():
    global _model

    if _model is None:
        # ONNX runtime, no torch: fits in Render's 512 MB free instance
        from fastembed import TextEmbedding

        _model = TextEmbedding(model_name=MODEL_NAME, threads=1)

    return _model


def embed(texts: list[str]) -> list[list[float]]:
    import numpy as np

    vectors = []
    for v in _get_model().embed(texts, batch_size=16):
        v = np.asarray(v, dtype=np.float32)
        norm = np.linalg.norm(v)
        vectors.append((v / norm if norm else v).tolist())

    return vectors

# ---------- Text extraction ----------

def _clean(text: str) -> str:
    return text.replace("\x00", "")


def _extract_text(filename: str, data: bytes) -> str:
    if not filename.lower().endswith(".pdf"):
        text = _clean(
            data.decode("utf-8", errors="ignore")
        ).strip()

    else:
        try:
            reader = PdfReader(io.BytesIO(data))

            if reader.is_encrypted and not reader.decrypt(""):
                raise DocumentReadError("PDF chiffré")

            pages = [
                _clean(page.extract_text() or "")
                for page in reader.pages
            ]

        except DocumentReadError:
            raise

        except (PyPdfError, ValueError, KeyError) as e:
            raise DocumentReadError(str(e)) from e

        text = "\n".join(pages).strip()

    if not text:
        raise DocumentReadError(
            "Aucun texte extractible (PDF scanné ?)"
        )

    return text


# ---------- Chunking ----------

def _split(text: str) -> list[str]:
    text = " ".join(text.split())

    chunks = []
    start = 0

    step = CHUNK_SIZE - CHUNK_OVERLAP

    while start < len(text):
        piece = text[start:start + CHUNK_SIZE].strip()

        if piece:
            chunks.append(piece)

        start += step

    return chunks[:MAX_CHUNKS]


# ---------- Document ingestion ----------

def ingest(
    db: Session,
    user_id: int,
    conversation_id: int | None,
    filename: str,
    data: bytes,
) -> Document:

    # Determine the document scope.
    count_query = (
        select(func.count())
        .select_from(Document)
        .where(Document.user_id == user_id)
    )

    if conversation_id is None:
        # Standalone documents.
        count_query = count_query.where(
            Document.conversation_id.is_(None)
        )

        limit = MAX_STANDALONE_DOCUMENTS

        limit_message = (
            f"Maximum {limit} standalone documents. "
            "Remove one to add another."
        )

    else:
        # Chat conversation documents.
        count_query = count_query.where(
            Document.conversation_id == conversation_id
        )

        limit = MAX_DOCUMENTS

        limit_message = (
            f"Maximum {limit} documents per conversation. "
            "Remove one to add another."
        )

    count = db.scalar(count_query) or 0

    if count >= limit:
        raise DocumentLimitError(limit_message)

    text = _extract_text(filename, data)

    pieces = _split(text)

    if not pieces:
        raise DocumentReadError("Document vide")

    try:
        doc = Document(
            user_id=user_id,
            conversation_id=conversation_id,
            filename=_clean(filename)[:255],
        )

        db.add(doc)
        db.flush()

        embeddings = embed(pieces)

        db.add_all(
            Chunk(
                user_id=user_id,
                document_id=doc.id,
                content=piece,
                embedding=emb,
            )
            for piece, emb in zip(pieces, embeddings)
        )

        db.commit()
        db.refresh(doc)

        return doc

    except Exception:
        db.rollback()
        raise


# ---------- Document scoping ----------

def _scoped(
    user_id: int,
    document_ids: list[int] | None,
    conversation_id: int | None = None,
):
    # Always isolate documents by user.
    q = select(Chunk).where(
        Chunk.user_id == user_id
    )

    # Restrict retrieval to a specific conversation.
    if conversation_id is not None:
        q = q.where(
            Chunk.document_id.in_(
                select(Document.id).where(
                    Document.conversation_id == conversation_id,
                    Document.user_id == user_id,
                )
            )
        )

    # Restrict retrieval to explicitly selected documents.
    # An empty list must not retrieve every document.
    if document_ids is not None:
        q = q.where(
            Chunk.document_id.in_(document_ids)
        )

    return q


# ---------- Semantic retrieval ----------

def retrieve(
    db: Session,
    user_id: int,
    query: str,
    k: int = 6,
    document_ids: list[int] | None = None,
    conversation_id: int | None = None,
) -> str:

    chunks = db.scalars(
        _scoped(
            user_id,
            document_ids,
            conversation_id,
        )
    ).all()

    if not chunks:
        return ""

    q = embed([query])[0]

    scored = sorted(
        chunks,
        key=lambda c: -sum(
            a * b
            for a, b in zip(q, c.embedding)
        ),
    )

    return "\n---\n".join(
        c.content for c in scored[:k]
    )


# ---------- Document sampling ----------

def sample(
    db: Session,
    user_id: int,
    document_ids: list[int] | None = None,
    k: int = 16,
    conversation_id: int | None = None,
) -> str:

    chunks = db.scalars(
        _scoped(
            user_id,
            document_ids,
            conversation_id,
        )
        .options(defer(Chunk.embedding))
        .order_by(Chunk.document_id, Chunk.id)
    ).all()

    if not chunks:
        return ""

    by_doc: dict[int, list[Chunk]] = {}

    for c in chunks:
        by_doc.setdefault(c.document_id, []).append(c)

    per_doc = max(2, k // len(by_doc))

    picked: list[Chunk] = []

    for group in by_doc.values():
        if len(group) > per_doc:
            step = len(group) / per_doc

            group = [
                group[int(i * step)]
                for i in range(per_doc)
            ]

        picked.extend(group)

    return "\n---\n".join(
        c.content for c in picked
    )
