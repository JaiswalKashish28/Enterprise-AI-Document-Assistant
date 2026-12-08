from html import escape
import ssl

import httpx
import truststore

from app.core.config import settings


BREVO_EMAILS_ENDPOINT = "https://api.brevo.com/v3/smtp/email"
BREVO_SSL_CONTEXT = truststore.SSLContext(ssl.PROTOCOL_TLS_CLIENT)


def send_password_reset_email(recipient: str, reset_link: str) -> None:
    if not settings.brevo_api_key or not settings.brevo_sender_email:
        raise RuntimeError("Brevo email delivery is not configured")

    payload = {
        "sender": {
            "name": settings.brevo_sender_name,
            "email": settings.brevo_sender_email,
        },
        "to": [{"email": recipient}],
        "subject": "Reset your DocuMind password",
        "textContent": (
            "We received a request to reset your DocuMind password. "
            "Use the link below within 15 minutes. If you did not request this, ignore this email.\n\n"
            f"{reset_link}\n"
        ),
        "htmlContent": (
            "We received a request to reset your DocuMind password. "
            "Use the link below within 15 minutes. If you did not request this, ignore this email."
            f'<p><a href="{escape(reset_link, quote=True)}">Reset your DocuMind password</a></p>'
        ),
    }

    try:
        response = httpx.post(
            BREVO_EMAILS_ENDPOINT,
            headers={
                "accept": "application/json",
                "api-key": settings.brevo_api_key,
                "content-type": "application/json",
            },
            json=payload,
            timeout=settings.brevo_request_timeout_seconds,
            verify=BREVO_SSL_CONTEXT,
        )
        response.raise_for_status()
    except httpx.TimeoutException as exc:
        raise RuntimeError("Brevo email request timed out") from exc
    except httpx.HTTPStatusError as exc:
        raise RuntimeError(
            f"Brevo email API returned HTTP {exc.response.status_code}"
        ) from exc
    except httpx.RequestError as exc:
        raise RuntimeError("Brevo email API request failed") from exc
