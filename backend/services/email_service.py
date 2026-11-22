"""
KadaiMate - Email Notification Service
Manages automated transactional emails:
1. Welcome Email: Sent upon registration welcoming the merchant to KadaiMate Kirana OS.
2. Password Reset Email: Secure time-limited password recovery link.
Supports standard SMTP (TLS/SSL) with resilient fallback logging in development/test environments.
"""

import os
import smtplib
import threading
import logging
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from pathlib import Path
from typing import Optional, Dict, Any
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
FRONTEND_URL = os.getenv("FRONTEND_URL", "http://localhost:8000")

# In-memory store of the last sent email for testing and diagnostics
LAST_SENT_EMAIL: Optional[Dict[str, Any]] = None


def is_smtp_configured() -> bool:
    """Checks if live SMTP credentials are configured."""
    return bool(SMTP_HOST and SMTP_USER and SMTP_PASSWORD and SMTP_PASSWORD != "your_app_password_here")


def _send_email_sync(to_email: str, subject: str, html_content: str, text_content: str) -> bool:
    """Internal synchronous sender handling SMTP transport and diagnostic capture."""
    global LAST_SENT_EMAIL
    LAST_SENT_EMAIL = {
        "to": to_email,
        "subject": subject,
        "html": html_content,
        "text": text_content,
        "simulated": False
    }

    if not is_smtp_configured():
        logger.info(f"[SIMULATED EMAIL] To: {to_email} | Subject: '{subject}'")
        LAST_SENT_EMAIL["simulated"] = True
        return True

    try:
        msg = MIMEMultipart("alternative")
        msg["Subject"] = subject
        msg["From"] = f"{SMTP_FROM_NAME} <{SMTP_FROM_EMAIL}>"
        msg["To"] = to_email

        msg.attach(MIMEText(text_content, "plain", "utf-8"))
        msg.attach(MIMEText(html_content, "html", "utf-8"))

        server = smtplib.SMTP(SMTP_HOST, SMTP_PORT, timeout=10)
        if SMTP_USE_TLS:
            server.starttls()
        server.login(SMTP_USER, SMTP_PASSWORD)
        server.sendmail(SMTP_FROM_EMAIL, [to_email], msg.as_string())
        server.quit()
        logger.info(f"Successfully dispatched live email to {to_email}")
        return True
    except Exception as exc:
        logger.warning(f"Failed to send email via SMTP ({exc}). Captured in diagnostic store.")
        LAST_SENT_EMAIL["simulated"] = True
        LAST_SENT_EMAIL["error"] = str(exc)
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
<html>
<head>
  <meta charset="utf-8">
  <title>Welcome to KadaiMate</title>
</head>
<body style="font-family: 'Plus Jakarta Sans', -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Helvetica, Arial, sans-serif; background-color: #F5F3ED; margin: 0; padding: 24px; color: #1E2922;">
  <div style="max-width: 600px; margin: 0 auto; background-color: #FFFFFF; border-radius: 12px; overflow: hidden; box-shadow: 0 4px 16px rgba(20, 37, 31, 0.08); border: 1px solid #E6E2D8;">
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
<html>
<head>
  <meta charset="utf-8">
  <title>Reset Password</title>
</head>
<body style="font-family: 'Plus Jakarta Sans', -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Helvetica, Arial, sans-serif; background-color: #F5F3ED; margin: 0; padding: 24px; color: #1E2922;">
  <div style="max-width: 600px; margin: 0 auto; background-color: #FFFFFF; border-radius: 12px; overflow: hidden; box-shadow: 0 4px 16px rgba(20, 37, 31, 0.08); border: 1px solid #E6E2D8;">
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
