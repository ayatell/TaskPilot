from email_validator import EmailNotValidError, EmailSyntaxError, validate_email
from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, status
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy import select
from sqlalchemy.orm import Session


import hashlib
from app.api.deps import get_current_user
from app.core.config import settings
from app.core.security import create_token, decode_claims, hash_password, verify_password
from app.db.session import get_db
from app.models import User
from app.schemas import (ForgotPassword, ResendCode, ResetPassword, Token,UserCreate, UserOut, VerifyEmail)
from app.services import email_verification as ev
from disposable_email_domains import blocklist


router = APIRouter(prefix="/auth", tags=["auth"])

def _normalize(email: str) -> str:
    try:
        normalized = validate_email(email, check_deliverability=True).normalized.lower()
    except EmailSyntaxError:
        raise HTTPException(422, "Invalid email format.")
    except EmailNotValidError:
        raise HTTPException(422, "This email doesn't exist. Enter a real email address.")
    if normalized.rsplit("@", 1)[1] in blocklist:
        raise HTTPException(422, "Disposable email addresses are not allowed.")
    return normalized

def _send_code(db: Session, user: User, bg: BackgroundTasks) -> None:
    try:
        code = ev.issue_code(db, user)
    except ev.CooldownError:
        return
    bg.add_task(ev.send_code_email, user.email, code, user.lang)

@router.post("/register", response_model=UserOut, status_code=201)
def register(data: UserCreate, bg: BackgroundTasks, db: Session = Depends(get_db)):
    email = _normalize(data.email)
    user = db.scalar(select(User).where(User.email == email))
    if user and user.email_verified:
        raise HTTPException(status.HTTP_409_CONFLICT, "Email already registered")
    if user:   # unverified: the latest registration wins until someone proves ownership
        user.hashed_password = hash_password(data.password)
        user.lang = data.lang
    else:
        user = User(email=email, hashed_password=hash_password(data.password), lang=data.lang)
        db.add(user)
    db.commit()
    db.refresh(user)
    _send_code(db, user, bg)
    return user



@router.post("/login", response_model=Token)
def login(form: OAuth2PasswordRequestForm = Depends(), db: Session = Depends(get_db)):
    user = db.scalar(select(User).where(User.email == form.username.lower()))
    if not user or not verify_password(form.password, user.hashed_password):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid email or password")
    if not user.email_verified:   # checked AFTER the password, so it leaks nothing
        raise HTTPException(status.HTTP_403_FORBIDDEN, "EMAIL_NOT_VERIFIED")
    return Token(access_token=create_token(user.id, settings.access_token_minutes, "access"))

@router.post("/verify-email", response_model=Token)
def verify_email(data: VerifyEmail, db: Session = Depends(get_db)):
    user = db.scalar(select(User).where(User.email == data.email.lower()))
    try:
        if not user:
            raise ev.CodeError("Invalid or expired code")
        ev.check_code(db, user, data.code)
    except ev.CodeError as e:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, str(e))
    return Token(access_token=create_token(user.id, settings.access_token_minutes, "access"))

@router.post("/resend-code", status_code=202)
def resend_code(data: ResendCode, bg: BackgroundTasks, db: Session = Depends(get_db)):
    user = db.scalar(select(User).where(User.email == data.email.lower()))
    if user and not user.email_verified:
        _send_code(db, user, bg)
    return {"detail": "If the account exists, a new code has been sent."}   # same answer either way

@router.get("/me", response_model=UserOut)
def me(user: User = Depends(get_current_user)):
    return user


def _pwd_fingerprint(user: User) -> str:
    # changes as soon as the password changes, so a reset link works only once
    return hashlib.sha256(user.hashed_password.encode()).hexdigest()[:16]


@router.post("/forgot-password", status_code=202)
def forgot_password(data: ForgotPassword, bg: BackgroundTasks, db: Session = Depends(get_db)):
    user = db.scalar(select(User).where(User.email == data.email.lower()))
    if user:
        token = create_token(user.id, settings.reset_token_minutes, "reset",
                             extra={"pwd": _pwd_fingerprint(user)})
        link = f"{settings.frontend_url}/reset-password?token={token}"
        bg.add_task(ev.send_reset_email, user.email, link, user.lang)
    return {"detail": "If the account exists, a reset link has been sent."}   # same answer either way


@router.post("/reset-password")
def reset_password(data: ResetPassword, db: Session = Depends(get_db)):
    claims = decode_claims(data.token, "reset")
    user = db.get(User, int(claims["sub"])) if claims else None
    if not user or claims.get("pwd") != _pwd_fingerprint(user):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "This link is invalid or has expired.")
    user.hashed_password = hash_password(data.new_password)
    user.email_verified = True      # they received the email, so they own the mailbox
    db.commit()
    return {"detail": "Password updated"}