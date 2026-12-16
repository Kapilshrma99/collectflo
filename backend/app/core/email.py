"""Email adapter. SMTP is used when configured; otherwise nothing leaves the machine."""

import logging
import smtplib
import ssl
import uuid
from email.message import EmailMessage
from pathlib import Path

from app.core.config import get_settings

log = logging.getLogger("collectflow.email")


def can_deliver() -> bool:
    """Whether a message can reach (or, in development, be read by) its recipient."""
    settings = get_settings()
    return settings.email_backend == "smtp" or settings.environment == "development"


def send_email(to: str, subject: str, body: str) -> None:
    settings = get_settings()
    message = EmailMessage()
    message["To"], message["Subject"] = to, subject
    message["From"] = settings.smtp_from or "no-reply@localhost"
    message.set_content(body)
    try:
        if settings.email_backend == "smtp":
            with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=15) as smtp:
                smtp.starttls(context=ssl.create_default_context())
                if settings.smtp_user:
                    smtp.login(settings.smtp_user, settings.smtp_password)
                smtp.send_message(message)
        elif settings.environment == "development":
            # Local mailbox so reset links are usable without SMTP. Bodies hold tokens: never log them.
            outbox = Path(settings.storage_dir) / "outbox"
            outbox.mkdir(parents=True, exist_ok=True)
            (outbox / f"{uuid.uuid4()}.eml").write_bytes(bytes(message))
        else:
            log.warning("email not sent: no SMTP backend configured (subject=%s)", subject)
    except (OSError, smtplib.SMTPException):
        log.exception("email delivery failed (subject=%s)", subject)
