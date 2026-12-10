"""
KadaiMate - Email Notification Service
Manages automated transactional emails:
1. Welcome Email: Sent upon registration welcoming the merchant to KadaiMate Kirana OS.
2. Password Reset Email: Secure time-limited password recovery link.
Supports standard SMTP (TLS/SSL) with resilient fallback logging in development/test environments.
"""

import os
import time
import smtplib
import threading
import logging
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from pathlib import Path
from typing import Optional, Dict, Any, Tuple
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent.parent
load_dotenv(BASE_DIR / ".env")

logger = logging.getLogger("kadaimate.email")

SMTP_HOST = os.getenv("SMTP_HOST", "")
SMTP_PORT = int(os.getenv("SMTP_PORT", "587"))
SMTP_USER = os.getenv("SMTP_USER", "")
SMTP_PASSWORD = os.getenv("SMTP_PASSWORD", "")
SMTP_FROM_EMAIL = os.getenv("SMTP_FROM_EMAIL", "noreply@kadaimate.com")
SMTP_FROM_NAME = os.getenv("SMTP_FROM_NAME", "KadaiMate Kirana OS")
SMTP_USE_TLS = os.getenv("SMTP_USE_TLS", "true").lower() in ("true", "1", "yes")
SMTP_TIMEOUT = int(os.getenv("SMTP_TIMEOUT", "10"))
FRONTEND_URL = os.getenv("FRONTEND_URL", "http://localhost:8000")

# In-memory store of the last sent email for testing and diagnostics
LAST_SENT_EMAIL: Optional[Dict[str, Any]] = None

# Deduplication guard to prevent duplicate emails from rapid repeated requests
_DEDUP_LOCK = threading.Lock()
_RECENT_EMAIL_CACHE: Dict[Tuple[str, str], float] = {}
_DEDUP_WINDOW_SECONDS = 30.0


def is_smtp_configured() -> bool:
    """Checks if live SMTP credentials are configured (excluding example placeholders)."""
    placeholder_users = {"", "your_email@gmail.com"}
    placeholder_pws = {"", "your_app_password_here"}
    return bool(
        SMTP_HOST
        and SMTP_USER not in placeholder_users
        and SMTP_PASSWORD not in placeholder_pws
    )


def get_email_config_status() -> Dict[str, Any]:
    """
    Validates email configuration without exposing sensitive credentials.
    Suitable for startup logs and /api/health diagnostics.
    """
    configured = is_smtp_configured()
    valid_port = 1 <= SMTP_PORT <= 65535
    return {
        "configured": configured,
        "mode": "smtp" if configured else "simulated",
        "host": SMTP_HOST or None,
        "port": SMTP_PORT if valid_port else None,
        "tls": SMTP_USE_TLS,
        "from_email": SMTP_FROM_EMAIL,
        "valid": valid_port and bool(SMTP_FROM_EMAIL),
    }


def _is_duplicate_send(to_email: str, subject: str) -> bool:
    """Prevents sending identical emails to the same recipient within the dedup window."""
    key = (to_email.lower().strip(), subject)
    now = time.monotonic()
    with _DEDUP_LOCK:
        # Prune stale entries
        stale = [k for k, ts in _RECENT_EMAIL_CACHE.items() if now - ts > _DEDUP_WINDOW_SECONDS]
        for k in stale:
            del _RECENT_EMAIL_CACHE[k]
        if key in _RECENT_EMAIL_CACHE:
            return True
        _RECENT_EMAIL_CACHE[key] = now
        return False


def _send_email_sync(
    to_email: str,
    subject: str,
    html_content: str,
    text_content: str,
    dedup: bool = True,
    max_retries: int = 2,
) -> bool:
    """Internal synchronous sender handling SMTP transport, retries, timeouts, and diagnostic capture."""
    global LAST_SENT_EMAIL

    if dedup and _is_duplicate_send(to_email, subject):
        logger.info(f"Suppressed duplicate email to {to_email} | Subject: '{subject}'")
        return True

    LAST_SENT_EMAIL = {
        "to": to_email,
        "subject": subject,
        "html": html_content,
        "text": text_content,
        "simulated": False,
    }

    if not is_smtp_configured():
        logger.info(f"[SIMULATED EMAIL] To: {to_email} | Subject: '{subject}'")
        LAST_SENT_EMAIL["simulated"] = True
        return True

    sender_email = (
        SMTP_USER
        if ("gmail.com" in SMTP_HOST.lower() and SMTP_FROM_EMAIL == "noreply@kadaimate.com" and SMTP_USER)
        else SMTP_FROM_EMAIL
    )

    msg = MIMEMultipart("alternative")
    msg["Subject"] = subject
    msg["From"] = f"{SMTP_FROM_NAME} <{sender_email}>"
    msg["To"] = to_email
    msg.attach(MIMEText(text_content, "plain", "utf-8"))
    msg.attach(MIMEText(html_content, "html", "utf-8"))

    last_error = ""
    use_ssl_fallback = False
    for attempt in range(max_retries + 1):
        server = None
        try:
            if SMTP_PORT == 465 or use_ssl_fallback:
                port_to_use = 465 if use_ssl_fallback else SMTP_PORT
                server = smtplib.SMTP_SSL(SMTP_HOST, port_to_use, timeout=SMTP_TIMEOUT)
                server.ehlo()
            else:
                server = smtplib.SMTP(SMTP_HOST, SMTP_PORT, timeout=SMTP_TIMEOUT)
                server.ehlo()
                if SMTP_USE_TLS:
                    server.starttls()
                    server.ehlo()
            server.login(SMTP_USER, SMTP_PASSWORD)
            server.sendmail(sender_email, [to_email], msg.as_string())
            logger.info(
                f"Successfully dispatched live email to {to_email}"
                + (" (via SSL 465 fallback)" if use_ssl_fallback else "")
            )
            return True
        except smtplib.SMTPAuthenticationError as auth_exc:
            # Never retry authentication failures and never log credentials
            last_error = f"SMTP authentication failed (code {auth_exc.smtp_code})"
            logger.error(f"SMTP authentication error sending to {to_email}: {last_error}")
            break
        except (smtplib.SMTPException, TimeoutError, OSError) as exc:
            last_error = str(exc)
            logger.warning(
                f"Email delivery attempt {attempt + 1}/{max_retries + 1} failed for {to_email}: {last_error}"
            )
            # If port 587 STARTTLS timed out or was refused, fall back to port 465 SSL on next attempt
            if SMTP_PORT == 587 and not use_ssl_fallback and isinstance(exc, (TimeoutError, OSError)):
                logger.info(f"Port 587 unreachable for {SMTP_HOST}; switching to SSL port 465 fallback.")
                use_ssl_fallback = True
            elif attempt < max_retries:
                time.sleep(0.5 * (attempt + 1))
        except Exception as exc:
            last_error = str(exc)
            logger.error(f"Unexpected email error for {to_email}: {last_error}")
            break
        finally:
            if server is not None:
                try:
                    server.quit()
                except Exception:
                    pass

    LAST_SENT_EMAIL["simulated"] = True
    LAST_SENT_EMAIL["error"] = last_error
    return False


def send_welcome_email(to_email: str, owner_name: str, shop_name: str, async_mode: bool = True) -> bool:
    """
    Sends an onboarding welcome email to a newly registered Kirana shopkeeper.
    Highlights regional voice commands, digital POS, inventory tracking, and Khata ledger.
    """
    subject = f"Welcome to KadaiMate Kirana OS, {owner_name}!"
    login_url = f"{FRONTEND_URL}/#auth"

    html_content = f"""
<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>Welcome to KadaiMate</title>
  <style>
    @media only screen and (max-width: 620px) {{
      .email-container {{ width: 100% !important; border-radius: 0 !important; }}
      .email-pad {{ padding: 20px 16px !important; }}
    }}
  </style>
</head>
<body style="font-family: 'Plus Jakarta Sans', -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Helvetica, Arial, sans-serif; background-color: #F5F3ED; margin: 0; padding: 24px 12px; color: #1E2922;">
  <table role="presentation" width="100%" cellspacing="0" cellpadding="0" border="0">
    <tr><td align="center">
  <div class="email-container" style="max-width: 600px; margin: 0 auto; background-color: #FFFFFF; border-radius: 12px; overflow: hidden; box-shadow: 0 4px 16px rgba(20, 37, 31, 0.08); border: 1px solid #E6E2D8; text-align: left;">
    <!-- Brand Header -->
    <div style="background-color: #14251F; padding: 32px 28px; text-align: center; border-bottom: 3px solid #D9A86C;">
      <h1 style="color: #FFFFFF; margin: 0; font-size: 26px; letter-spacing: -0.5px;">Kadai<span style="color: #D9A86C;">Mate</span></h1>
      <p style="color: #B7D5B0; margin: 6px 0 0 0; font-size: 14px; font-weight: 500;">AI-Powered, Voice-First Kirana Management OS</p>
    </div>

    <!-- Content Body -->
    <div style="padding: 32px 28px;">
      <h2 style="color: #14251F; font-size: 20px; margin-top: 0;">Namaste & Welcome, {owner_name}!</h2>
      <p style="font-size: 15px; line-height: 1.6; color: #3B4D44;">
        Congratulations on registering <strong>{shop_name}</strong> on KadaiMate. We are thrilled to empower your store with cutting-edge retail intelligence tailored specifically for Indian Kirana shopkeepers.
      </p>

      <!-- Highlights Box -->
      <div style="background-color: #FAF8F5; border: 1px solid #E6E2D8; border-radius: 8px; padding: 20px; margin: 24px 0;">
        <h3 style="color: #1A3B2B; font-size: 16px; margin: 0 0 12px 0;">🚀 What you can do with KadaiMate:</h3>
        <ul style="margin: 0; padding-left: 20px; font-size: 14px; line-height: 1.8; color: #3B4D44;">
          <li><strong>🎙️ 6-Language Voice Assistant:</strong> Manage sales, restock inventory, check revenue, and record Khata credit speaking naturally in Tamil, Hindi, English, Telugu, Malayalam, or Kannada.</li>
          <li><strong>⚡ Instant POS Billing:</strong> Lightning-fast barcode scanning and single-tap checkout.</li>
          <li><strong>📦 Smart Inventory:</strong> Automatic fractional stock tracking (kg, packets, litres) with low-stock alerts.</li>
          <li><strong>📒 Digital Khata (Udhar):</strong> Track customer credit balances and send payment reminders.</li>
          <li><strong>📊 Live Analytics:</strong> Daily revenue, profit margins, and weekly trend graphs.</li>
        </ul>
      </div>

      <div style="text-align: center; margin: 32px 0;">
        <a href="{login_url}" style="background-color: #1A3B2B; color: #FFFFFF; padding: 14px 28px; font-size: 15px; font-weight: 600; text-decoration: none; border-radius: 8px; display: inline-block;">
          Sign In to Your Store Dashboard ➔
        </a>
      </div>

      <p style="font-size: 13px; color: #6E7C74; line-height: 1.5; border-top: 1px solid #E6E2D8; padding-top: 16px;">
        Need assistance or have questions? Our support team is here to assist your retail growth every day.
      </p>
    </div>

    <!-- Footer -->
    <div style="background-color: #FAF8F5; padding: 16px 28px; text-align: center; font-size: 12px; color: #8C9990;">
      © 2026 KadaiMate Technologies. Built for national competition excellence and retail empowerment across India.
    </div>
  </div>
    </td></tr>
  </table>
</body>
</html>
"""
    text_content = f"""
Welcome to KadaiMate Kirana OS, {owner_name}!

Congratulations on registering {shop_name} on KadaiMate.
Access your store dashboard here: {login_url}

Features available for your store:
- 6-Language Voice Assistant (Tamil, Hindi, English, Telugu, Malayalam, Kannada)
- Fast POS Billing & Fractional Inventory Tracking
- Digital Customer Khata (Udhar) Ledger
- Real-Time Daily Revenue & Profit Analytics

Wishing your store thriving prosperity!
- The KadaiMate Team
"""

    if async_mode:
        thread = threading.Thread(target=_send_email_sync, args=(to_email, subject, html_content, text_content), daemon=True)
        thread.start()
        return True
    return _send_email_sync(to_email, subject, html_content, text_content)


def send_password_reset_email(to_email: str, owner_name: str, reset_link: str, expires_in_minutes: int = 15, async_mode: bool = True) -> bool:
    """
    Sends a secure password reset link to the shopkeeper.
    The link is single-use and expires after the specified duration.
    """
    subject = "Reset Your KadaiMate Store Password"
    html_content = f"""
<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>Reset Password</title>
  <style>
    @media only screen and (max-width: 620px) {{
      .email-container {{ width: 100% !important; border-radius: 0 !important; }}
      .email-pad {{ padding: 20px 16px !important; }}
    }}
  </style>
</head>
<body style="font-family: 'Plus Jakarta Sans', -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Helvetica, Arial, sans-serif; background-color: #F5F3ED; margin: 0; padding: 24px 12px; color: #1E2922;">
  <table role="presentation" width="100%" cellspacing="0" cellpadding="0" border="0">
    <tr><td align="center">
  <div class="email-container" style="max-width: 600px; margin: 0 auto; background-color: #FFFFFF; border-radius: 12px; overflow: hidden; box-shadow: 0 4px 16px rgba(20, 37, 31, 0.08); border: 1px solid #E6E2D8; text-align: left;">
    <!-- Header -->
    <div style="background-color: #14251F; padding: 28px; text-align: center; border-bottom: 3px solid #D9A86C;">
      <h1 style="color: #FFFFFF; margin: 0; font-size: 24px;">Kadai<span style="color: #D9A86C;">Mate</span></h1>
      <p style="color: #B7D5B0; margin: 4px 0 0 0; font-size: 13px;">Password Recovery Request</p>
    </div>

    <!-- Body -->
    <div style="padding: 32px 28px;">
      <h2 style="color: #14251F; font-size: 18px; margin-top: 0;">Hello {owner_name},</h2>
      <p style="font-size: 15px; line-height: 1.6; color: #3B4D44;">
        We received a request to reset the password for your KadaiMate store account associated with <strong>{to_email}</strong>.
      </p>
      <p style="font-size: 15px; line-height: 1.6; color: #3B4D44;">
        Click the button below to choose a new password. This secure link is valid for <strong>{expires_in_minutes} minutes</strong> and can only be used once:
      </p>

      <div style="text-align: center; margin: 32px 0;">
        <a href="{reset_link}" style="background-color: #1A3B2B; color: #FFFFFF; padding: 14px 28px; font-size: 15px; font-weight: 600; text-decoration: none; border-radius: 8px; display: inline-block;">
          Reset My Store Password ➔
        </a>
      </div>

      <p style="font-size: 13px; color: #6E7C74; line-height: 1.5;">
        Or copy and paste this URL into your browser:<br>
        <a href="{reset_link}" style="color: #1A3B2B; word-break: break-all;">{reset_link}</a>
      </p>

      <div style="background-color: #FFF9EE; border-left: 4px solid #D9A86C; padding: 12px 16px; margin-top: 24px; border-radius: 4px;">
        <p style="font-size: 13px; color: #7D5C2E; margin: 0;">
          <strong>Security Notice:</strong> If you did not request this password reset, please ignore this email. Your store account remains secure and no changes have been made.
        </p>
      </div>
    </div>

    <!-- Footer -->
    <div style="background-color: #FAF8F5; padding: 16px 28px; text-align: center; font-size: 12px; color: #8C9990;">
      © 2026 KadaiMate Technologies. Protecting India's Kirana Stores.
    </div>
  </div>
    </td></tr>
  </table>
</body>
</html>
"""
    text_content = f"""
Hello {owner_name},

A password reset request was initiated for your KadaiMate account ({to_email}).
Please use the following secure link to reset your password (valid for {expires_in_minutes} minutes):
{reset_link}

If you did not make this request, you can safely ignore this message.
- The KadaiMate Team
"""

    if async_mode:
        thread = threading.Thread(target=_send_email_sync, args=(to_email, subject, html_content, text_content), daemon=True)
        thread.start()
        return True
    return _send_email_sync(to_email, subject, html_content, text_content)
