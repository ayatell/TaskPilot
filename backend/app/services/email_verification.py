import hashlib
import hmac
import logging
import secrets
import smtplib
from datetime import datetime, timedelta, timezone
from email.message import EmailMessage

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models import EmailCode, User

logger = logging.getLogger(__name__)

MAX_ATTEMPTS = 5
RESEND_COOLDOWN = 60  # seconds


class CodeError(Exception):
    """Wrong, expired or exhausted code."""


class CooldownError(Exception):
    """A code was sent less than RESEND_COOLDOWN seconds ago."""


def _hash(user_id: int, code: str) -> str:
    # HMAC with the server secret: a leaked DB row can't be brute-forced offline
    return hmac.new(settings.jwt_secret.encode(), f"{user_id}:{code}".encode(), hashlib.sha256).hexdigest()


def issue_code(db: Session, user: User) -> str:
    now = datetime.now(timezone.utc)
    row = db.scalar(select(EmailCode).where(EmailCode.user_id == user.id))
    if row and (now - row.sent_at).total_seconds() < RESEND_COOLDOWN:
        raise CooldownError()

    code = f"{secrets.randbelow(1_000_000):06d}"
    if row is None:
        row = EmailCode(user_id=user.id)
        db.add(row)
    row.code_hash = _hash(user.id, code)
    row.expires_at = now + timedelta(minutes=settings.verify_code_minutes)
    row.attempts = 0
    row.sent_at = now
    db.commit()
    return code


def check_code(db: Session, user: User, code: str) -> None:
    now = datetime.now(timezone.utc)
    row = db.scalar(select(EmailCode).where(EmailCode.user_id == user.id))
    if row is None or row.expires_at < now:
        raise CodeError("Invalid or expired code")
    if row.attempts >= MAX_ATTEMPTS:
        raise CodeError("Too many attempts. Request a new code.")

    row.attempts += 1
    if not hmac.compare_digest(row.code_hash, _hash(user.id, code)):
        db.commit()                      # persist the failed attempt
        raise CodeError("Invalid or expired code")

    user.email_verified = True
    db.delete(row)
    db.commit()


def _deliver(msg: EmailMessage) -> None:
    """Never raises (runs in a background task)."""
    if not settings.smtp_host:                       # dev fallback: print in the console
        print(f"\n[EMAIL to {msg['To']}] {msg['Subject']}\n{msg.get_content()}\n")
        return
    try:
        if settings.smtp_port == 465:
            server = smtplib.SMTP_SSL(settings.smtp_host, 465, timeout=15)
        else:
            server = smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=15)
            server.starttls()
        with server:
            if settings.smtp_user:
                server.login(settings.smtp_user, settings.smtp_password)
            server.send_message(msg)
    except Exception:
        logger.exception("Could not send email to %s", msg["To"])


def _message(to: str, subject: str, body: str) -> EmailMessage:
    msg = EmailMessage()
    msg["From"] = settings.smtp_from or settings.smtp_user
    msg["To"] = to
    msg["Subject"] = subject
    msg.set_content(body)
    return msg


def send_code_email(to: str, code: str, lang: str) -> None:
    fr = lang == "fr"
    m = settings.verify_code_minutes
    _deliver(_message(
        to,
        "TaskPilot : ton code de vérification" if fr else "TaskPilot: your verification code",
        f"Ton code est : {code}\nIl expire dans {m} minutes.\nSi ce n'est pas toi, ignore ce message."
        if fr else
        f"Your code is: {code}\nIt expires in {m} minutes.\nIf this wasn't you, ignore this message.",
    ))


def send_reset_email(to: str, link: str, lang: str) -> None:
    fr = lang == "fr"
    m = settings.reset_token_minutes
    _deliver(_message(
        to,
        "TaskPilot : réinitialisation du mot de passe" if fr else "TaskPilot: reset your password",
        f"Clique sur ce lien pour choisir un nouveau mot de passe :\n{link}\n\n"
        f"Le lien expire dans {m} minutes et ne fonctionne qu'une fois.\nSi ce n'est pas toi, ignore ce message."
        if fr else
        f"Click this link to choose a new password:\n{link}\n\n"
        f"The link expires in {m} minutes and works only once.\nIf this wasn't you, ignore this message.",
    ))