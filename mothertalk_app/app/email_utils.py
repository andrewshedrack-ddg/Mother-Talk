import os
import smtplib
import ssl
from email.message import EmailMessage

from flask import current_app, url_for
from itsdangerous import URLSafeTimedSerializer, BadSignature, SignatureExpired

CONFIRM_SALT = "email-confirm"
CONFIRM_MAX_AGE = 24 * 3600  # a confirmation link works for one day


def mail_configured():
    return bool(os.environ.get("SMTP_HOST")
                and os.environ.get("SMTP_USER")
                and os.environ.get("SMTP_PASSWORD"))


def _serializer():
    return URLSafeTimedSerializer(current_app.config["SECRET_KEY"])


def confirm_token(user_id):
    """A signed, timed token for the confirmation link."""
    return _serializer().dumps(user_id, salt=CONFIRM_SALT)


def verify_confirm_token(token):
    try:
        return _serializer().loads(token, salt=CONFIRM_SALT,
                                   max_age=CONFIRM_MAX_AGE)
    except (BadSignature, SignatureExpired):
        return None


def _send(to_address, subject, body_text):
    if not mail_configured():
        current_app.logger.warning("Mail not configured; skipped email to %s", to_address)
        return False
    host = os.environ.get("SMTP_HOST")
    port = int(os.environ.get("SMTP_PORT", "587"))
    user = os.environ.get("SMTP_USER")
    password = os.environ.get("SMTP_PASSWORD")
    sender = os.environ.get("SMTP_FROM") or user
    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = sender
    msg["To"] = to_address
    msg.set_content(body_text)
    try:
        context = ssl.create_default_context()
        with smtplib.SMTP(host, port, timeout=20) as server:
            server.starttls(context=context)
            server.login(user, password)
            server.send_message(msg)
        return True
    except Exception as exc:  # noqa: BLE001 - mail must never break sign-up
        current_app.logger.warning("Could not send email to %s: %s", to_address, exc)
        return False


def send_confirmation_email(user):
    token = confirm_token(user.id)
    link = url_for("auth.confirm_email", token=token, _external=True)
    body = (
        f"Karibu, {user.username}!\n\n"
        "You created a MotherTalk account. Please confirm your email "
        "address by opening this link:\n\n"
        f"{link}\n\n"
        "The link works for one day. If you did not create this "
        "account, just ignore this email.\n\n"
        "MotherTalk — stories that keep our languages alive."
    )
    return _send(user.email, "Confirm your MotherTalk email", body)


def send_welcome_email(user):
    """The welcome email, sent once the address is confirmed."""
    body = (
        f"Karibu, {user.username}!\n\n"
        "Your MotherTalk email is confirmed and your account is ready. "
        "Open MotherTalk, pick a story, and start learning — every "
        "story you finish earns XP and grows your streak.\n\n"
        "MotherTalk — stories that keep our languages alive."
    )
    return _send(user.email, "Welcome to MotherTalk", body)


def send_reset_otp_email(user, code):
    body = (
        f"Karibu, {user.username}!\n\n"
        "You asked to reset your MotherTalk password. Your code is:\n\n"
        f"{code}\n\n"
        "Type it on the reset page within 10 minutes, together with "
        "your new password. If you did not ask for this, just ignore "
        "this email — your password stays the same.\n\n"
        "MotherTalk — stories that keep our languages alive."
    )
    return _send(user.email, "Your MotherTalk password reset code", body)
