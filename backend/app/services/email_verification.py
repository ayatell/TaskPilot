import hashlib
import hmac
import logging
import secrets
import smtplib
from datetime import datetime, timedelta, timezone
from email.message import EmailMessage
from email.utils import parseaddr

import httpx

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
    text_part = msg.get_body(preferencelist=("plain",))
    html_part = msg.get_body(preferencelist=("html",))
    text = text_part.get_content() if text_part else ""
    html = html_part.get_content() if html_part else None

    # 1) Brevo HTTPS API (port 443, not blocked on Render free)
    if settings.brevo_api_key:
        name, address = parseaddr(msg["From"])
        payload = {
            "sender": {"name": name or "TaskPilot", "email": address},
            "to": [{"email": msg["To"]}],
            "subject": msg["Subject"],
            "textContent": text,
        }
        if html:
            payload["htmlContent"] = html
        try:
            resp = httpx.post(
                "https://api.brevo.com/v3/smtp/email",
                headers={"api-key": settings.brevo_api_key, "accept": "application/json"},
                json=payload,
                timeout=15,
            )
            if resp.status_code >= 400:
                logger.error("Brevo error %s for %s: %s", resp.status_code, msg["To"], resp.text)
        except Exception:
            logger.exception("Could not send email to %s", msg["To"])
        return

    # 2) Dev fallback: print in the console
    if not settings.smtp_host:
        print(f"\n[EMAIL to {msg['To']}] {msg['Subject']}\n{text}\n")
        return

    # 3) Classic SMTP (local dev)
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

        
def _message(to: str, subject: str, body: str, html: str | None = None) -> EmailMessage:
    msg = EmailMessage()
    msg["From"] = settings.smtp_from or settings.smtp_user
    msg["To"] = to
    msg["Subject"] = subject
    msg.set_content(body)
    if html:
        msg.add_alternative(html, subtype="html")
    return msg


def _code_html(title: str, intro: str, code: str, outro: str, footer: str) -> str:
    return f"""\
<div style="background:#f5f8ff;padding:32px 16px;font-family:Arial,Helvetica,sans-serif;">
  <div style="max-width:480px;margin:0 auto;background:#ffffff;border-radius:16px;
              padding:32px;border:1px solid #d6e0f5;">
    <div style="font-size:22px;font-weight:800;color:#2563eb;">🧭 TaskPilot</div>
    <h1 style="font-size:20px;color:#0f172a;margin:24px 0 8px;">{title}</h1>
    <p style="color:#475569;font-size:15px;line-height:1.6;margin:0 0 24px;">{intro}</p>
    <div style="text-align:center;margin:24px 0;">
      <span style="display:inline-block;background:#eef3ff;color:#2563eb;font-size:34px;
                   font-weight:800;letter-spacing:10px;padding:14px 24px;border-radius:12px;">
        {code}
      </span>
    </div>
    <p style="color:#475569;font-size:15px;line-height:1.6;margin:0 0 24px;">{outro}</p>
    <hr style="border:none;border-top:1px solid #e2e8f0;margin:24px 0;">
    <p style="color:#94a3b8;font-size:12px;line-height:1.5;margin:0;">{footer}</p>
  </div>
</div>"""


def send_code_email(to: str, code: str, lang: str) -> None:
    m = settings.verify_code_minutes
    if lang == "fr":
        subject = "Bienvenue sur TaskPilot 🧭 Voici ton code"
        body = (
            "Bienvenue sur TaskPilot ! 🎉\n\n"
            "On est ravis de t'avoir à bord. Ton assistant d'étude est prêt à "
            "t'aider à organiser tes révisions sans stress.\n\n"
            f"Ton code de vérification : {code}\n\n"
            f"Il est valable {m} minutes. Entre-le dans l'application pour "
            "activer ton compte.\n\n"
            "Bonne révision et à très vite,\n"
            "L'équipe TaskPilot\n\n"
            "Si tu n'es pas à l'origine de cette inscription, ignore simplement ce message."
        )
        html = _code_html(
            "Bienvenue à bord ! 🎉",
            "On est ravis de t'accueillir. Ton assistant d'étude est prêt à t'aider "
            "à organiser tes révisions sans stress. Il ne manque qu'une étape : "
            "entre ce code dans l'application.",
            code,
            f"Ce code est valable <strong>{m} minutes</strong>.<br><br>"
            "Bonne révision et à très vite,<br>L'équipe TaskPilot 💙",
            "Si tu n'es pas à l'origine de cette inscription, ignore simplement ce message.",
        )
    else:
        subject = "Welcome to TaskPilot 🧭 Here's your code"
        body = (
            "Welcome to TaskPilot! 🎉\n\n"
            "We're so happy to have you on board. Your study assistant is ready "
            "to help you plan your revision without the stress.\n\n"
            f"Your verification code: {code}\n\n"
            f"It's valid for {m} minutes. Enter it in the app to activate your account.\n\n"
            "Happy studying, and see you soon,\n"
            "The TaskPilot team\n\n"
            "If you didn't sign up, you can safely ignore this message."
        )
        html = _code_html(
            "Welcome aboard! 🎉",
            "We're so happy to have you here. Your study assistant is ready to help "
            "you plan your revision without the stress. Just one more step: enter "
            "this code in the app.",
            code,
            f"This code is valid for <strong>{m} minutes</strong>.<br><br>"
            "Happy studying, and see you soon,<br>The TaskPilot team 💙",
            "If you didn't sign up, you can safely ignore this message.",
        )
    _deliver(_message(to, subject, body, html))


   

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