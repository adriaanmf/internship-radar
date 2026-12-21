import asyncio
import html
import logging
import smtplib
from email.message import EmailMessage
from email.utils import parseaddr

import httpx

from app.core.config import get_settings

logger = logging.getLogger(__name__)
RESEND_API_URL = "https://api.resend.com/emails"
BREVO_API_URL = "https://api.brevo.com/v3/smtp/email"


def _build_verification_email(
    *,
    to_email: str,
    full_name: str,
    code: str,
    expire_minutes: int,
    language: str,
    from_addr: str,
) -> EmailMessage:
    safe_name = html.escape(full_name or "Candidate")
    safe_code = html.escape(code)

    if language == "es":
        subject = f"Tu código de verificación de Internship Radar: {code}"
        text_body = (
            f"Hola {full_name or 'candidato/a'},\n\n"
            f"Tu código de verificación de 6 dígitos es: {code}\n\n"
            f"Caduca en {expire_minutes} minutos. Si no solicitaste esta cuenta, "
            "puedes ignorar este mensaje."
        )
        html_body = (
            f"<p>Hola {safe_name},</p>"
            "<p>Tu código de verificación de 6 dígitos para <strong>Internship Radar</strong> "
            "es:</p>"
            f"<p style='font-size:28px;font-weight:bold;letter-spacing:6px'>{safe_code}</p>"
            f"<p>Este código caduca en {expire_minutes} minutos.</p>"
        )
    else:
        subject = f"Your Internship Radar verification code: {code}"
        text_body = (
            f"Hi {full_name or 'there'},\n\n"
            f"Your 6-digit verification code is: {code}\n\n"
            f"It expires in {expire_minutes} minutes. If you did not create this account, "
            "you can safely ignore this email."
        )
        html_body = (
            f"<p>Hi {safe_name},</p>"
            "<p>Your 6-digit verification code for <strong>Internship Radar</strong> is:</p>"
            f"<p style='font-size:28px;font-weight:bold;letter-spacing:6px'>{safe_code}</p>"
            f"<p>This code expires in {expire_minutes} minutes.</p>"
        )

    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = from_addr
    msg["To"] = to_email
    msg.set_content(text_body)
    msg.add_alternative(html_body, subtype="html")
    return msg


def _send_via_smtp(
    *,
    host: str,
    port: int,
    user: str,
    password: str,
    msg: EmailMessage,
) -> None:
    if port == 465:
        with smtplib.SMTP_SSL(host, port, timeout=15) as server:
            if user and password:
                server.login(user, password)
            server.send_message(msg)
    else:
        with smtplib.SMTP(host, port, timeout=15) as server:
            server.starttls()
            if user and password:
                server.login(user, password)
            server.send_message(msg)


async def send_verification_email(
    *,
    to_email: str,
    full_name: str,
    code: str,
    language: str = "en",
    http_client: httpx.AsyncClient | None = None,
) -> None:
    """Deliver a 6-digit email verification code via Resend, SMTP, or dev console."""
    settings = get_settings()
    provider = settings.email_provider

    if provider == "console":
        logger.info("Email verification code generated for %s (console mode)", to_email)
        return

    msg = _build_verification_email(
        to_email=to_email,
        full_name=full_name,
        code=code,
        expire_minutes=settings.verification_code_expire_minutes,
        language=language,
        from_addr=settings.email_from,
    )

    if provider == "resend":
        if not settings.resend_api_key:
            raise RuntimeError("RESEND_API_KEY must be configured when EMAIL_PROVIDER=resend")
        owns_client = http_client is None
        client = http_client or httpx.AsyncClient(timeout=15.0)
        try:
            response = await client.post(
                RESEND_API_URL,
                headers={
                    "Authorization": f"Bearer {settings.resend_api_key}",
                    "Content-Type": "application/json",
                },
                json={
                    "from": settings.email_from,
                    "to": [to_email],
                    "subject": msg["Subject"],
                    "html": msg.get_body(preferencelist=("html",)).get_content(),
                    "text": msg.get_body(preferencelist=("plain",)).get_content(),
                },
            )
            response.raise_for_status()
        finally:
            if owns_client:
                await client.aclose()
        return

    if provider == "brevo":
        if not settings.brevo_api_key:
            raise RuntimeError("BREVO_API_KEY must be configured when EMAIL_PROVIDER=brevo")
        sender_name, sender_email = parseaddr(settings.email_from)
        sender_email = sender_email or settings.email_from
        owns_client = http_client is None
        client = http_client or httpx.AsyncClient(timeout=15.0)
        try:
            response = await client.post(
                BREVO_API_URL,
                headers={
                    "api-key": settings.brevo_api_key,
                    "Content-Type": "application/json",
                    "accept": "application/json",
                },
                json={
                    "sender": {
                        "name": sender_name or "Internship Radar",
                        "email": sender_email,
                    },
                    "to": [{"email": to_email, "name": full_name or to_email}],
                    "subject": msg["Subject"],
                    "htmlContent": msg.get_body(preferencelist=("html",)).get_content(),
                    "textContent": msg.get_body(preferencelist=("plain",)).get_content(),
                },
            )
            response.raise_for_status()
        finally:
            if owns_client:
                await client.aclose()
        return

    if provider == "smtp":
        if not settings.smtp_host:
            raise RuntimeError("SMTP_HOST must be configured when EMAIL_PROVIDER=smtp")
        await asyncio.to_thread(
            _send_via_smtp,
            host=settings.smtp_host,
            port=settings.smtp_port,
            user=settings.smtp_user,
            password=settings.smtp_password,
            msg=msg,
        )
        return

    raise RuntimeError(f"Unsupported email provider: {provider}")
