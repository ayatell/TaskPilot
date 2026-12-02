from app.core.config import settings
import smtplib

print("host:", repr(settings.smtp_host), "port:", settings.smtp_port)
print("user:", repr(settings.smtp_user))
print("password length:", len(settings.smtp_password))   # doit être 16

s = smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=15)
s.set_debuglevel(1)
s.starttls()
s.login(settings.smtp_user, settings.smtp_password)
print("LOGIN OK")

from email.message import EmailMessage

msg = EmailMessage()
msg["From"] = settings.smtp_from or settings.smtp_user
msg["To"] = "ayayaabde@gmail.com"
msg["Subject"] = "Test TaskPilot"
msg.set_content("Ça marche.")
s.send_message(msg)
print("MAIL ENVOYÉ")
s.quit()