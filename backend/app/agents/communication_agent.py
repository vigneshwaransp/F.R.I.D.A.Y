"""Communication Agent: Gmail, WhatsApp Web, and Telegram drafting + explicit approval gate."""

from __future__ import annotations

from typing import Any, Dict, Optional

from app.automation.app_launcher import open_application
from app.automation.browser_control import browser_controller
from app.security.permissions import permission_manager


PLATFORM_URLS = {
    "whatsapp": "https://web.whatsapp.com",
    "gmail": "https://mail.google.com",
    "telegram": "https://web.telegram.org",
}


async def open_communication_platform(platform: str) -> Dict[str, Any]:
    """Open WhatsApp Web, Gmail, or Telegram."""
    p = (platform or "").strip().lower()
    if p in ("whatsapp", "whatsapp web"):
        return await browser_controller.navigate(PLATFORM_URLS["whatsapp"], new_tab=True)
    if p in ("gmail", "email", "mail"):
        return await browser_controller.navigate(PLATFORM_URLS["gmail"], new_tab=True)
    if p in ("telegram", "telegram web"):
        # Try desktop app if installed, else Telegram Web
        desk = open_application("telegram")
        if desk.get("success"):
            return desk
        return await browser_controller.navigate(PLATFORM_URLS["telegram"], new_tab=True)
    return {"success": False, "error": f"Unsupported communication platform '{platform}'."}


async def prepare_and_confirm_message(
    platform: str,
    recipient: str,
    content: str,
    subject: str = "",
    attachment_path: Optional[str] = None,
    send_immediately_if_approved: bool = False,
) -> Dict[str, Any]:
    """
    Draft a message or email, open the platform draft UI where supported,
    and ALWAYS require explicit user approval before any send action.
    """
    plat = (platform or "").strip().lower()
    recip = (recipient or "").strip()
    body = (content or "").strip()

    if not recip or recip.lower() in ("friend", "someone", "contact", "him", "her", "them"):
        return {
            "success": False,
            "requires_clarification": True,
            "error": (
                "Recipient is ambiguous. Please specify an exact contact name, phone number, "
                "or email address before FRIDAY can prepare or send the message."
            ),
        }

    if not body:
        return {"success": False, "error": "Message content cannot be empty."}

    # Open the target communication platform so user can inspect the draft
    open_res = await open_communication_platform(plat)

    draft_details: Dict[str, Any] = {
        "platform": plat,
        "recipient": recip,
        "subject": subject,
        "content": body,
        "attachment": attachment_path,
        "browser_opened": bool(open_res.get("success")),
    }

    # For Gmail, try opening the compose popup via URL query parameters (safe draft, never sends)
    if plat in ("gmail", "email", "mail") and open_res.get("success"):
        from urllib.parse import quote_plus

        compose_url = (
            f"https://mail.google.com/mail/?view=cm&fs=1"
            f"&to={quote_plus(recip)}"
            f"&su={quote_plus(subject or 'Message from FRIDAY')}"
            f"&body={quote_plus(body)}"
        )
        await browser_controller.navigate(compose_url, new_tab=False)

    approval_type = "send_email" if plat in ("gmail", "email", "mail") else "send_message"
    summary = (
        f"Platform: {plat.title()}\n"
        f"Recipient: {recip}\n"
        + (f"Subject: {subject}\n" if subject else "")
        + f"Message: {body}"
    )

    if not send_immediately_if_approved:
        # Draft-only mode: request explicit send confirmation if user wants to send now
        approved = await permission_manager.request_approval(
            approval_type=approval_type,
            title=f"Approve {plat.title()} Send",
            summary=summary,
            details=draft_details,
        )
        if not approved:
            return {
                "success": True,
                "status": "draft_saved_not_sent",
                "message": "Draft prepared. Send was NOT approved, so no message was sent.",
                "draft": draft_details,
            }

    else:
        approved = await permission_manager.request_approval(
            approval_type=approval_type,
            title=f"Confirm Sending via {plat.title()}",
            summary=summary,
            details=draft_details,
        )
        if not approved:
            return {
                "success": True,
                "status": "cancelled_by_user",
                "message": "Message send cancelled. Nothing was transmitted.",
                "draft": draft_details,
            }

    # Only reach here when user explicitly clicked/confirmed Approve
    return {
        "success": True,
        "status": "approved_ready_in_ui",
        "message": (
            f"User approved sending to {recip} on {plat.title()}. "
            "If you are signed in to the open browser tab, click Send or confirm final dispatch."
        ),
        "draft": draft_details,
    }
