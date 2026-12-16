import asyncio
import resend
from app.core.config import settings
import structlog

logger = structlog.get_logger()


def _send_resend_sync(to_email: str, subject: str, html_body: str) -> bool:
    """Synchronous Resend API call — runs in thread pool to avoid blocking the event loop."""
    resend.api_key = settings.RESEND_API_KEY
    from_address = f"{settings.EMAILS_FROM_NAME} <{settings.EMAILS_FROM_EMAIL}>"

    params: resend.Emails.SendParams = {
        "from": from_address,
        "to": [to_email],
        "subject": subject,
        "html": html_body,
    }
    response = resend.Emails.send(params)
    if not response.get("id"):
        logger.error("Resend returned no ID", response=response)
        return False
    return True


async def send_email(to_email: str, subject: str, html_body: str) -> bool:
    """Async wrapper — runs Resend SDK call in a thread so FastAPI stays non-blocking."""
    if not settings.RESEND_API_KEY:
        logger.warning("RESEND_API_KEY not configured — skipping email send",
                       to=to_email, subject=subject)
        return False
    try:
        success = await asyncio.to_thread(_send_resend_sync, to_email, subject, html_body)
        if success:
            logger.info("Email sent via Resend", to=to_email, subject=subject)
        return success
    except Exception as e:
        logger.error("Resend email failed", to=to_email, error=str(e))
        return False


async def send_verification_email(to_email: str, verify_url: str) -> bool:
    subject = "Verify your CommUnity account"
    html_body = f"""
    <!DOCTYPE html>
    <html>
    <body style="margin:0;padding:0;background:#f4f4f5;font-family:Inter,system-ui,sans-serif;">
      <table width="100%" cellpadding="0" cellspacing="0" style="background:#f4f4f5;padding:40px 0;">
        <tr>
          <td align="center">
            <table width="560" cellpadding="0" cellspacing="0" style="background:#ffffff;border-radius:12px;overflow:hidden;box-shadow:0 2px 8px rgba(0,0,0,0.08);">
              <!-- Header -->
              <tr>
                <td style="background:linear-gradient(135deg,#6366f1 0%,#8b5cf6 100%);padding:36px 40px;text-align:center;">
                  <h1 style="margin:0;color:#ffffff;font-size:28px;font-weight:700;letter-spacing:-0.5px;">CommUnity</h1>
                  <p style="margin:8px 0 0;color:rgba(255,255,255,0.85);font-size:14px;">Connecting people, solving problems</p>
                </td>
              </tr>
              <!-- Body -->
              <tr>
                <td style="padding:40px 40px 32px;">
                  <h2 style="margin:0 0 12px;color:#111827;font-size:22px;font-weight:600;">Verify your email address</h2>
                  <p style="margin:0 0 24px;color:#6b7280;font-size:15px;line-height:1.6;">
                    Welcome to CommUnity! Click the button below to verify your email address and activate your account.
                    This link expires in <strong>24 hours</strong>.
                  </p>
                  <table cellpadding="0" cellspacing="0">
                    <tr>
                      <td style="border-radius:8px;background:linear-gradient(135deg,#6366f1 0%,#8b5cf6 100%);">
                        <a href="{verify_url}"
                           style="display:inline-block;padding:14px 32px;color:#ffffff;text-decoration:none;font-size:15px;font-weight:600;letter-spacing:0.2px;">
                          Verify my email &rarr;
                        </a>
                      </td>
                    </tr>
                  </table>
                  <p style="margin:28px 0 0;color:#9ca3af;font-size:13px;line-height:1.5;">
                    If the button doesn&apos;t work, copy and paste this link into your browser:<br>
                    <a href="{verify_url}" style="color:#6366f1;word-break:break-all;">{verify_url}</a>
                  </p>
                </td>
              </tr>
              <!-- Footer -->
              <tr>
                <td style="background:#f9fafb;padding:20px 40px;border-top:1px solid #e5e7eb;">
                  <p style="margin:0;color:#9ca3af;font-size:12px;text-align:center;">
                    If you didn&apos;t create a CommUnity account, you can safely ignore this email.
                  </p>
                </td>
              </tr>
            </table>
          </td>
        </tr>
      </table>
    </body>
    </html>
    """
    return await send_email(to_email, subject, html_body)


async def send_password_reset_email(to_email: str, reset_url: str) -> bool:
    subject = "Reset your CommUnity password"
    html_body = f"""
    <!DOCTYPE html>
    <html>
    <body style="margin:0;padding:0;background:#f4f4f5;font-family:Inter,system-ui,sans-serif;">
      <table width="100%" cellpadding="0" cellspacing="0" style="background:#f4f4f5;padding:40px 0;">
        <tr>
          <td align="center">
            <table width="560" cellpadding="0" cellspacing="0" style="background:#ffffff;border-radius:12px;overflow:hidden;box-shadow:0 2px 8px rgba(0,0,0,0.08);">
              <tr>
                <td style="background:linear-gradient(135deg,#6366f1 0%,#8b5cf6 100%);padding:36px 40px;text-align:center;">
                  <h1 style="margin:0;color:#ffffff;font-size:28px;font-weight:700;">CommUnity</h1>
                </td>
              </tr>
              <tr>
                <td style="padding:40px 40px 32px;">
                  <h2 style="margin:0 0 12px;color:#111827;font-size:22px;font-weight:600;">Reset your password</h2>
                  <p style="margin:0 0 24px;color:#6b7280;font-size:15px;line-height:1.6;">
                    We received a request to reset your password. Click below to set a new one.
                    This link expires in <strong>1 hour</strong>.
                  </p>
                  <table cellpadding="0" cellspacing="0">
                    <tr>
                      <td style="border-radius:8px;background:linear-gradient(135deg,#6366f1 0%,#8b5cf6 100%);">
                        <a href="{reset_url}"
                           style="display:inline-block;padding:14px 32px;color:#ffffff;text-decoration:none;font-size:15px;font-weight:600;">
                          Reset my password &rarr;
                        </a>
                      </td>
                    </tr>
                  </table>
                  <p style="margin:28px 0 0;color:#9ca3af;font-size:13px;line-height:1.5;">
                    If you didn&apos;t request a password reset, you can safely ignore this email.<br>
                    <a href="{reset_url}" style="color:#6366f1;word-break:break-all;">{reset_url}</a>
                  </p>
                </td>
              </tr>
              <tr>
                <td style="background:#f9fafb;padding:20px 40px;border-top:1px solid #e5e7eb;">
                  <p style="margin:0;color:#9ca3af;font-size:12px;text-align:center;">
                    This link will expire in 1 hour for your security.
                  </p>
                </td>
              </tr>
            </table>
          </td>
        </tr>
      </table>
    </body>
    </html>
    """
    return await send_email(to_email, subject, html_body)
