"""
GuardNexa-safety - Unified WhatsApp & Normal SMS Notification Dispatcher
Ensures all child emergency alerts go strictly to the Parent's registered number
(never the child's number) and supports both WhatsApp and SMS delivery.
"""
import os
import re
import logging
import urllib.parse
from typing import Dict, Any, Optional
import httpx

logger = logging.getLogger(__name__)


def clean_phone_digits(phone: Optional[str]) -> str:
    """Return digits only (with country code if present) for wa.me links."""
    if not phone:
        return ""
    return re.sub(r"[^0-9]", "", phone)


def normalize_e164(phone: Optional[str], default_cc: str = "+91") -> str:
    """Normalize a phone string into E.164 format for SMS/WhatsApp APIs."""
    if not phone:
        return ""
    trimmed = phone.strip()
    digits = clean_phone_digits(trimmed)
    if not digits:
        return ""
    if trimmed.startswith("+"):
        return f"+{digits}"
    if len(digits) == 10:
        return f"{default_cc}{digits}"
    return f"+{digits}"


def resolve_parent_recipient(cursor, child_user_id: str) -> Dict[str, str]:
    """
    Resolve the Parent Portal's registered phone & WhatsApp numbers for a child.
    Explicitly avoids returning the child's own registered phone number.
    """
    cursor.execute("SELECT full_name, phone_number FROM users WHERE id = ?", (child_user_id,))
    child_row = cursor.fetchone()
    child_name = child_row["full_name"] if child_row else "Child (Ward)"
    child_phone_norm = normalize_e164(child_row["phone_number"]) if child_row else ""

    parent_name = "Parent / Guardian"
    parent_phone = ""
    parent_whatsapp = ""
    parent_id = None

    # 1. Prefer an actual registered PARENT / GUARDIAN linked via parent_child_relationships
    cursor.execute("""
        SELECT u.id, u.full_name, u.phone_number, u.parent_whatsapp, u.role
        FROM parent_child_relationships r
        JOIN users u ON u.id = r.parent_id
        WHERE r.child_id = ? AND r.status = 'APPROVED'
        ORDER BY CASE WHEN u.role = 'PARENT' THEN 0 ELSE 1 END, r.created_at ASC
    """, (child_user_id,))
    for linked_parent in cursor.fetchall():
        cand_phone = normalize_e164(linked_parent["phone_number"])
        cand_wa = normalize_e164(linked_parent["parent_whatsapp"] or linked_parent["phone_number"])
        if (cand_phone and cand_phone != child_phone_norm) or (cand_wa and cand_wa != child_phone_norm):
            parent_id = linked_parent["id"]
            parent_name = linked_parent["full_name"] or parent_name
            if cand_phone and cand_phone != child_phone_norm:
                parent_phone = cand_phone
            if cand_wa and cand_wa != child_phone_norm:
                parent_whatsapp = cand_wa
            break

    # 2. Also check primary emergency contact configured during registration
    cursor.execute(
        "SELECT contact_name, phone_number, parent_whatsapp FROM emergency_contacts WHERE user_id = ? ORDER BY is_primary DESC, created_at DESC",
        (child_user_id,)
    )
    for ec in cursor.fetchall():
        ec_phone = normalize_e164(ec["phone_number"])
        ec_wa = normalize_e164(ec["parent_whatsapp"] or ec["phone_number"])
        if not parent_phone and ec_phone and ec_phone != child_phone_norm:
            parent_phone = ec_phone
            parent_name = ec["contact_name"] or parent_name
        if not parent_whatsapp and ec_wa and ec_wa != child_phone_norm:
            parent_whatsapp = ec_wa
            parent_name = ec["contact_name"] or parent_name

    # 3. Fallback to any registered PARENT user whose number differs from the child's
    if not parent_phone and not parent_whatsapp:
        cursor.execute(
            "SELECT id, full_name, phone_number, parent_whatsapp FROM users WHERE role IN ('PARENT', 'GUARDIAN') ORDER BY created_at DESC"
        )
        for p in cursor.fetchall():
            p_phone = normalize_e164(p["phone_number"])
            p_wa = normalize_e164(p["parent_whatsapp"] or p["phone_number"])
            if p_phone and p_phone != child_phone_norm:
                parent_id = parent_id or p["id"]
                parent_name = p["full_name"] or parent_name
                parent_phone = p_phone
                parent_whatsapp = p_wa or p_phone
                break

    if not parent_whatsapp:
        parent_whatsapp = parent_phone
    if not parent_phone:
        parent_phone = parent_whatsapp

    return {
        "child_name": child_name,
        "parent_id": parent_id or "parent_rajesh",
        "parent_name": parent_name,
        "parent_phone": parent_phone,
        "parent_whatsapp": parent_whatsapp,
    }


async def _send_twilio_message(to_addr: str, from_addr: str, body: str) -> bool:
    sid = os.getenv("TWILIO_ACCOUNT_SID", "").strip()
    token = os.getenv("TWILIO_AUTH_TOKEN", "").strip()
    if not sid or not token or not to_addr or not from_addr:
        return False

    url = f"https://api.twilio.com/2010-04-01/Accounts/{sid}/Messages.json"
    try:
        async with httpx.AsyncClient(timeout=8.0) as client:
            res = await client.post(
                url,
                auth=(sid, token),
                data={"From": from_addr, "To": to_addr, "Body": body},
            )
            if res.status_code in (200, 201):
                return True
            logger.warning("[Twilio] Delivery failed (%s): %s", res.status_code, res.text[:200])
    except Exception as exc:
        logger.warning("[Twilio] Request error: %s", exc)
    return False


async def _send_meta_whatsapp(to_phone_e164: str, body: str) -> bool:
    token = os.getenv("WHATSAPP_ACCESS_TOKEN", "").strip()
    phone_id = os.getenv("WHATSAPP_PHONE_NUMBER_ID", "").strip()
    digits = clean_phone_digits(to_phone_e164)
    if not token or not phone_id or not digits:
        return False

    url = f"https://graph.facebook.com/v20.0/{phone_id}/messages"
    try:
        async with httpx.AsyncClient(timeout=8.0) as client:
            res = await client.post(
                url,
                headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
                json={
                    "messaging_product": "whatsapp",
                    "to": digits,
                    "type": "text",
                    "text": {"preview_url": True, "body": body},
                },
            )
            if res.status_code in (200, 201):
                return True
            logger.warning("[Meta WhatsApp] Delivery failed (%s): %s", res.status_code, res.text[:200])
    except Exception as exc:
        logger.warning("[Meta WhatsApp] Request error: %s", exc)
    return False


async def _send_fast2sms(to_phone_e164: str, body: str) -> bool:
    api_key = os.getenv("FAST2SMS_API_KEY", "").strip()
    digits = clean_phone_digits(to_phone_e164)
    if not api_key or not digits:
        return False
    # Fast2SMS expects 10-digit Indian mobile numbers
    local_num = digits[-10:] if len(digits) >= 10 else digits
    try:
        async with httpx.AsyncClient(timeout=8.0) as client:
            res = await client.post(
                "https://www.fast2sms.com/dev/bulkV2",
                headers={"authorization": api_key, "Content-Type": "application/json"},
                json={"route": "q", "message": body, "language": "english", "numbers": local_num},
            )
            if res.status_code == 200 and res.json().get("return") is True:
                return True
            logger.warning("[Fast2SMS] Delivery failed (%s): %s", res.status_code, res.text[:200])
    except Exception as exc:
        logger.warning("[Fast2SMS] Request error: %s", exc)
    return False


async def dispatch_whatsapp_and_sms(
    to_phone: Optional[str],
    message: str,
    whatsapp_phone: Optional[str] = None,
    include_client_links: bool = True,
) -> Dict[str, Any]:
    """
    Dispatch a notification over BOTH WhatsApp and normal SMS.
    Uses configured cloud gateways (Twilio / Meta WhatsApp Cloud API / Fast2SMS)
    when credentials are present, and optionally returns client fallback URLs.
    """
    sms_e164 = normalize_e164(to_phone or whatsapp_phone)
    wa_e164 = normalize_e164(whatsapp_phone or to_phone)

    twilio_sid = os.getenv("TWILIO_ACCOUNT_SID", "").strip()
    twilio_token = os.getenv("TWILIO_AUTH_TOKEN", "").strip()
    twilio_sms_from = os.getenv("TWILIO_SMS_FROM", "").strip()
    twilio_wa_from = os.getenv("TWILIO_WHATSAPP_FROM", "").strip()
    meta_wa_token = os.getenv("WHATSAPP_ACCESS_TOKEN", "").strip()
    meta_wa_phone_id = os.getenv("WHATSAPP_PHONE_NUMBER_ID", "").strip()
    fast2sms_key = os.getenv("FAST2SMS_API_KEY", "").strip()

    sms_sent = False
    whatsapp_sent = False

    if twilio_sid and twilio_token and twilio_sms_from and sms_e164:
        sms_sent = await _send_twilio_message(sms_e164, twilio_sms_from, message)
    elif fast2sms_key and sms_e164:
        sms_sent = await _send_fast2sms(sms_e164, message)

    if meta_wa_token and meta_wa_phone_id and wa_e164:
        whatsapp_sent = await _send_meta_whatsapp(wa_e164, message)
    elif twilio_sid and twilio_token and twilio_wa_from and wa_e164:
        wa_from = twilio_wa_from if twilio_wa_from.startswith("whatsapp:") else f"whatsapp:{twilio_wa_from}"
        whatsapp_sent = await _send_twilio_message(f"whatsapp:{wa_e164}", wa_from, message)

    sms_gateway_configured = bool((twilio_sid and twilio_token and twilio_sms_from) or fast2sms_key)
    wa_gateway_configured = bool((meta_wa_token and meta_wa_phone_id) or (twilio_sid and twilio_token and twilio_wa_from))

    result: Dict[str, Any] = {
        "recipient_phone": sms_e164,
        "recipient_whatsapp": wa_e164,
        "sms_sent": sms_sent,
        "whatsapp_sent": whatsapp_sent,
        "sms_gateway_configured": sms_gateway_configured,
        "whatsapp_gateway_configured": wa_gateway_configured,
    }

    if include_client_links:
        wa_digits = clean_phone_digits(wa_e164)
        encoded = urllib.parse.quote(message)
        result["whatsapp_url"] = f"https://wa.me/{wa_digits}?text={encoded}" if wa_digits else ""
        result["sms_url"] = f"sms:{sms_e164}?body={encoded}" if sms_e164 else ""

    return result


async def send_otp_via_twilio_verify(to_phone: str) -> Dict[str, Any]:
    """
    Send a real 6-digit OTP SMS via Twilio Verify API (works on Twilio Free Trial accounts).
    """
    sid = os.getenv("TWILIO_ACCOUNT_SID", "").strip()
    token = os.getenv("TWILIO_AUTH_TOKEN", "").strip()
    verify_sid = os.getenv("TWILIO_VERIFY_SID", "").strip()
    to_e164 = normalize_e164(to_phone)

    if not (sid and token and verify_sid and to_e164):
        return {"configured": False, "sent": False, "error": "Twilio Verify not configured"}

    url = f"https://verify.twilio.com/v2/Services/{verify_sid}/Verifications"
    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            res = await client.post(url, auth=(sid, token), data={"To": to_e164, "Channel": "sms"})
            if res.status_code in (200, 201):
                return {"configured": True, "sent": True, "to": to_e164}
            err_msg = res.text[:250]
            logger.warning("[Twilio Verify] Send failed (%s): %s", res.status_code, err_msg)
            return {"configured": True, "sent": False, "error": err_msg}
    except Exception as exc:
        logger.warning("[Twilio Verify] Request error: %s", exc)
        return {"configured": True, "sent": False, "error": str(exc)}


async def check_otp_via_twilio_verify(to_phone: str, code: str) -> bool:
    """
    Verify a 6-digit OTP code against Twilio Verify API.
    """
    sid = os.getenv("TWILIO_ACCOUNT_SID", "").strip()
    token = os.getenv("TWILIO_AUTH_TOKEN", "").strip()
    verify_sid = os.getenv("TWILIO_VERIFY_SID", "").strip()
    to_e164 = normalize_e164(to_phone)

    if not (sid and token and verify_sid and to_e164 and code):
        return False

    url = f"https://verify.twilio.com/v2/Services/{verify_sid}/VerificationCheck"
    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            res = await client.post(url, auth=(sid, token), data={"To": to_e164, "Code": code.strip()})
            if res.status_code in (200, 201):
                data = res.json()
                return data.get("status") == "approved"
            logger.warning("[Twilio Verify] Check failed (%s): %s", res.status_code, res.text[:200])
    except Exception as exc:
        logger.warning("[Twilio Verify] Check error: %s", exc)
    return False
