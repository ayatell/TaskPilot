from contextlib import asynccontextmanager
from app.models import User

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from datetime import datetime, timedelta, timezone
from sqlalchemy import delete
from app import models  # noqa: F401  (registers tables)
from app.api import auth, chat, dashboard, documents, planning, tasks, library, quiz, conversations, summaries
from app.core.config import settings
from app.db.session import Base, engine, SessionLocal


@asynccontextmanager
async def lifespan(app: FastAPI):
    Base.metadata.create_all(engine)
    with SessionLocal() as db:
        cutoff = datetime.now(timezone.utc) - timedelta(hours=24)
        db.execute(delete(User).where(User.email_verified.is_(False), User.created_at < cutoff))
        db.commit()
    yield


app = FastAPI(title="TaskPilot", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[o.strip() for o in settings.cors_origins.split(",")],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth.router)
app.include_router(tasks.router)
app.include_router(planning.router)
app.include_router(dashboard.router)
app.include_router(chat.router)
app.include_router(documents.router)
app.include_router(library.router)
app.include_router(quiz.router)
app.include_router(conversations.router)
app.include_router(summaries.router)



@app.get("/health")
def health():
    return {"status": "ok"}