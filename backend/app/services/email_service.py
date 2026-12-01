"""Outgoing email over SMTP (Brevo in production: smtp-relay.brevo.com, port 2525 - Render Free blocks
25/465/587 but not 2525).

535 "authentication failed" checklist (see smtp_diagnosis below, which logs it without secrets):
- SMTP_USERNAME must be the Brevo *SMTP login* shown under SMTP & API -> SMTP (e.g. 9a1b2c001@smtp-brevo.com),
  not the account email and not the relay host name.
- SMTP_PASSWORD must be an *SMTP key* (starts with "xsmtpsib-"), not an API key ("xkeysib-") or the
  account password.
- Values pasted into a hosting dashboard often carry a trailing newline/space or quotes; they are
  stripped here because a single extra character makes Brevo answer 535.
- Brevo "Authorized IPs" (Security settings) blocks unknown sender IPs; Render's outbound IPs are shared
  and change, so that restriction must be off for SMTP.
"""
import logging
import os
import smtplib
from email.message import EmailMessage

from dotenv import load_dotenv

load_dotenv()

logger = logging.getLogger(__name__)


def _env(name: str, default: str = "") -> str:
    """Environment value with surrounding whitespace and quotes removed."""
    return (os.getenv(name) or default).strip().strip('"\'').strip()


def smtp_settings() -> dict:
    settings = {
        "host": _env("SMTP_HOST"),
        "port": _env("SMTP_PORT", "587"),
        "username": _env("SMTP_USERNAME"),
        "password": _env("SMTP_PASSWORD"),
        "from_email": _env("SMTP_FROM_EMAIL"),
    }
    if not all([settings["host"], settings["username"], settings["password"], settings["from_email"]]):
        raise RuntimeError("SMTP configuration is incomplete.")
    try:
        settings["port"] = int(settings["port"])
    except ValueError:
        raise RuntimeError("SMTP configuration is incomplete.") from None
    return settings


def smtp_diagnosis(settings: dict) -> list[str]:
    """Likely causes of an authentication failure, derived from the *shape* of the settings only.
    Never includes the password or the full username."""
    problems = []
    username, password, host = settings["username"], settings["password"], settings["host"]
    if "brevo" in host or "sendinblue" in host:
        if password.startswith("xkeysib-"):
            problems.append("SMTP_PASSWORD is a Brevo API key (xkeysib-); use an SMTP key (xsmtpsib-)")
        elif not password.startswith("xsmtpsib-"):
            problems.append("SMTP_PASSWORD does not look like a Brevo SMTP key (expected prefix xsmtpsib-)")
        if not username.endswith("@smtp-brevo.com"):
            problems.append("SMTP_USERNAME is not the Brevo SMTP login (expected ...@smtp-brevo.com from "
                            "SMTP & API -> SMTP)")
        if username == host:
            problems.append("SMTP_USERNAME is the relay host name, not the login")
        if not problems:
            problems.append("credentials look well-formed: regenerate the SMTP key in Brevo, check that the "
                            "account's SMTP sending is active, and turn off Security -> Authorized IPs")
    if any(ch.isspace() for ch in password):
        problems.append("SMTP_PASSWORD contains whitespace inside the value")
    return problems


def _deliver(message: EmailMessage, settings: dict) -> None:
    host, port = settings["host"], settings["port"]
    connection = smtplib.SMTP_SSL(host, port, timeout=15) if port == 465 else smtplib.SMTP(host, port, timeout=15)
    with connection as server:
        server.ehlo()
        if port != 465:
            server.starttls()
            server.ehlo()
        server.login(settings["username"], settings["password"])
        server.send_message(message)


def _send(to_email: str, subject: str, body: str, reply_to: str | None, failure: str, purpose: str) -> None:
    settings = smtp_settings()
    message = EmailMessage()
    message["Subject"] = subject
    message["From"] = settings["from_email"]
    message["To"] = to_email
    if reply_to:
        message["Reply-To"] = reply_to
    message.set_content(body)
    try:
        _deliver(message, settings)
    except smtplib.SMTPAuthenticationError as error:
        logger.error("SMTP authentication failed for %s (host=%s port=%s code=%s); likely cause: %s",
                     purpose, settings["host"], settings["port"], error.smtp_code,
                     "; ".join(smtp_diagnosis(settings)))
        raise RuntimeError(failure) from None
    except (smtplib.SMTPException, OSError, ValueError) as error:
        logger.error("SMTP delivery failed for %s (host=%s port=%s): %s %s", purpose, settings["host"],
                     settings["port"], type(error).__name__, getattr(error, "smtp_code", ""))
        raise RuntimeError(failure) from None


def send_otp_email(to_email: str, otp: str) -> bool:
    """Send OTP to the user's email address."""
    _send(to_email, "Trialshopy - Email Verification", f"""
Hello,

Welcome to Trialshopy!

Your email verification OTP is: {otp}

This OTP is valid for 5 minutes.

Please do not share this OTP with anyone.

Regards,
Trialshopy Team
""", None, "Unable to send verification email.", "verification OTP")
    return True


def send_password_reset_email(to_email: str, otp: str) -> bool:
    _send(to_email, "Trialshopy - Password Reset", f"""
Hello,

We received a request to reset your Trialshopy password.

Your password reset OTP is: {otp}

This OTP is valid for 5 minutes.
Do not share this OTP with anyone.

If you did not request this reset, you can ignore this email.

Regards,
Trialshopy Team
""", None, "Unable to send password reset email.", "password reset")
    return True


def send_plain_email(to_email: str, subject: str, body: str, reply_to: str | None = None) -> None:
    """Send a plain-text email with the configured SMTP account. Raises RuntimeError when SMTP is
    not configured or delivery fails; callers decide whether that is fatal."""
    _send(to_email, subject, body, reply_to, "Email delivery failed.", "plain email")
