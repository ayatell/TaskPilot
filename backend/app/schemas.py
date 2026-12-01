from datetime import date, datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field, model_validator

class UserCreate(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=72)  # bcrypt limit is 72 bytes
    lang: Literal["fr", "en"] = "fr"


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    email: EmailStr
    lang: str


class Token(BaseModel):
    access_token: str
    token_type: str = "bearer"


class ForgotPassword(BaseModel):
    email: EmailStr


class ResetPassword(BaseModel):
    token: str
    new_password: str = Field(min_length=8, max_length=72)


class TaskCreate(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=2000)
    subject: str | None = Field(default=None, max_length=100)
    priority: int = Field(default=2, ge=1, le=3)
    due_date: date | None = None
    estimated_minutes: int = Field(default=60, ge=5, le=1440)


class TaskUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=2000)
    subject: str | None = Field(default=None, max_length=100)
    priority: int | None = Field(default=None, ge=1, le=3)
    status: Literal["todo", "doing", "done"] | None = None
    due_date: date | None = None
    estimated_minutes: int | None = Field(default=None, ge=5, le=1440)
    actual_minutes: int | None = Field(default=None, ge=1, le=1440)


class TaskOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    title: str
    description: str | None
    subject: str | None
    priority: int
    status: str
    due_date: date | None
    estimated_minutes: int
    actual_minutes: int | None


class ProgressOut(BaseModel):
    done: int
    total: int


class DashboardOut(BaseModel):
    today: list[TaskOut]
    upcoming: list[TaskOut]
    overdue: list[TaskOut]
    progress: ProgressOut


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=4000)
    conversation_id: int | None = None
    document_ids: list[int] | None = Field(default=None, max_length=50)
    broad: bool = False        # True = spread excerpts across documents (summaries)


class ProposedAction(BaseModel):
    type: Literal["create_task"]
    task: TaskCreate


class RankedTask(BaseModel):
    task_id: int
    title: str
    due_date: date | None
    priority: int
    score: int
    quadrant: Literal["do_now", "schedule", "quick", "later"]
    reason: Literal["overdue", "due_today", "due_soon", "due_this_week", "later", "no_deadline"]


class ChatResponse(BaseModel):
    conversation_id: int
    reply: str
    actions: list[ProposedAction]
    ranking: list[RankedTask] | None = None


class TaskBulkCreate(BaseModel):
    tasks: list[TaskCreate] = Field(min_length=1, max_length=20)


class PlanRequest(BaseModel):
    # {"2026-11-16": 120, ...} = available minutes per day
    availability: dict[date, Annotated[int, Field(ge=0, le=1440)]] = Field(min_length=1, max_length=31)


class BlockOut(BaseModel):
    task_id: int
    title: str
    day: date
    minutes: int


class PlanOut(BaseModel):
    blocks: list[BlockOut]
    unscheduled: list[int]
    warnings: list[str]

class DocumentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    conversation_id: int | None = None
    filename: str
    created_at: datetime


class SavedItemCreate(BaseModel):
    kind: Literal["quiz", "summary"]
    title: str = Field(min_length=1, max_length=200)
    content: str = Field(min_length=1, max_length=100000)


class SavedItemOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    kind: str
    title: str
    content: str
    created_at: datetime



class QuizRequest(BaseModel):
    document_ids: list[int] | None = Field(
        default=None,
        max_length=50,
    )

    count: int = Field(default=5, ge=3, le=50)

    from_tasks: bool = False

    topic: str | None = Field(
        default=None,
        max_length=300,
    )

    standalone: bool = False

    @model_validator(mode="after")
    def validate_source(self):
        if self.standalone:
            if not self.document_ids:
                raise ValueError(
                    "Select a PDF before generating a quiz."
                )

            if self.from_tasks:
                raise ValueError(
                    "Standalone quizzes cannot use tasks."
                )

        return self


class QuizQuestion(BaseModel):
    model_config = ConfigDict(
        str_strip_whitespace=True
    )

    question: str = Field(
        min_length=1,
        max_length=500,
    )

    options: list[str] = Field(
        min_length=4,
        max_length=4,
    )

    answer: int = Field(
        strict=True,
        ge=0,
        le=3,
    )

    explanation: str = Field(
        min_length=1,
        max_length=1000,
    )

    @model_validator(mode="after")
    def validate_question(self):
        if self.answer >= len(self.options):
            raise ValueError(
                "Answer index out of range."
            )

        if any(not option.strip() for option in self.options):
            raise ValueError(
                "Answer options cannot be empty."
            )

        normalized_options = [
            option.strip().casefold()
            for option in self.options
        ]

        if len(set(normalized_options)) != len(self.options):
            raise ValueError(
                "Answer options must be distinct."
            )

        return self


class QuizOut(BaseModel):
    title: str
    questions: list[QuizQuestion]





# ---------- Conversations ----------

class ConversationCreate(BaseModel):
    title: str = Field(
        default="New conversation",
        min_length=1,
        max_length=200,
    )








class ConversationUpdate(BaseModel):
    title: str | None = Field(
        default=None,
        min_length=1,
        max_length=200,
    )








class ConversationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    
    id: int
    title: str
    
    created_at: datetime
    updated_at: datetime









class ConversationRename(BaseModel):
    title: str = Field(
        min_length=1,
        max_length=200,
    )




class MessageOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    role: str
    content: str
    metadata_json: dict | None = None
    created_at: datetime


class MessageCreate(BaseModel):
    role: Literal["user", "assistant"] = "assistant"
    content: str = Field(min_length=1, max_length=4000)
    metadata_json: dict | None = None

class SummaryRequest(BaseModel):
    document_ids: list[int] | None = Field(default=None, max_length=50)
    topic: str | None = Field(default=None, max_length=500)

class SummaryOut(BaseModel):
    title: str
    content: str

class VerifyEmail(BaseModel):
    email: EmailStr
    code: str = Field(pattern=r"^\d{6}$")


class ResendCode(BaseModel):
    email: EmailStr