import logging
import json
import re
import requests
from django.conf import settings

logger = logging.getLogger(__name__)


def format_whatsapp_message(user, app_reminder, milestone_label, days_left):
    """
    Constructs a formatted WhatsApp fallback text message.
    """
    return (
        f"Account Notification:\n\n"
        f"Hello *{user.username}*,\n\n"
        f"Your *{app_reminder.app_name}* service period expires on *{app_reminder.expiry_date}*. You have *{days_left}* day(s) left.\n\n"
        f"Please review your service details.\n"
        f"-- Reminder Team"
    )


def normalize_phone(phone_str, default_country_code="91"):
    if not phone_str:
        return ""
    # Strip any prefix like 'whatsapp:' if present
    cleaned = str(phone_str).replace('whatsapp:', '').strip()
    # Strip all non-digit characters (parentheses, hyphens, spaces, plus signs, dots)
    cleaned = re.sub(r'\D', '', cleaned)
    # If 10-digit mobile number, automatically prefix default country code (e.g. 91 for India)
    if len(cleaned) == 10:
        cleaned = f"{default_country_code}{cleaned}"
    return cleaned


def send_expiry_whatsapp(user, app_reminder, milestone_label, days_left):
    """
    Dispatches a WhatsApp message using Meta WhatsApp Business Cloud API (or Console logger).
    Returns (success: bool, response_or_error: str)
    """
    recipient_phone = user.whatsapp_number
    if not recipient_phone:
        return False, "User has no WhatsApp number configured."

    provider = getattr(settings, 'WHATSAPP_PROVIDER', 'META_CLOUD').upper()
    clean_phone = normalize_phone(recipient_phone)

    if provider == 'CONSOLE_LOG':
        message_text = format_whatsapp_message(user, app_reminder, milestone_label, days_left)
        logger.info(f"[WHATSAPP MOCK] To: {clean_phone} | Msg: {message_text}")
        return True, f"[CONSOLE_LOG] WhatsApp message simulated successfully to {clean_phone}"

    return _send_via_meta_cloud(user, app_reminder, clean_phone, milestone_label, days_left)


def _send_via_meta_cloud(user, app_reminder, recipient_phone, milestone_label, days_left):
    """
    Sends WhatsApp message via Meta WhatsApp Business Cloud API.
    Supports auto-fallback for language code variations (e.g. 'en' vs 'en_US').
    """
    phone_number_id = getattr(settings, 'META_WHATSAPP_PHONE_NUMBER_ID', None)
    access_token = getattr(settings, 'META_WHATSAPP_ACCESS_TOKEN', None)
    template_name = getattr(settings, 'META_WHATSAPP_TEMPLATE_NAME', 'send_reminder')
    primary_lang = getattr(settings, 'META_WHATSAPP_TEMPLATE_LANGUAGE', 'en')

    if not phone_number_id or not access_token:
        return False, "Meta Cloud API credentials (META_WHATSAPP_PHONE_NUMBER_ID / META_WHATSAPP_ACCESS_TOKEN) are missing."

    to_number = normalize_phone(recipient_phone)
    url = f"https://graph.facebook.com/v20.0/{phone_number_id}/messages"
    headers = {
        "Authorization": f"Bearer {access_token}",
        "Content-Type": "application/json"
    }

    if template_name:
        # Try primary language, and if 132001 (translation not found), try alternative ('en' <-> 'en_US')
        languages_to_try = [primary_lang]
        if primary_lang in ['en', 'en_US', 'en_GB']:
            alternatives = [l for l in ['en', 'en_US', 'en_GB'] if l != primary_lang]
            languages_to_try.extend(alternatives)

        last_error = ""
        for lang_code in languages_to_try:
            payload = {
                "messaging_product": "whatsapp",
                "to": to_number,
                "type": "template",
                "template": {
                    "name": template_name,
                    "language": {
                        "code": lang_code
                    },
                    "components": [
                        {
                            "type": "body",
                            "parameters": [
                                {"type": "text", "text": str(user.username)},
                                {"type": "text", "text": str(app_reminder.app_name)},
                                {"type": "text", "text": str(app_reminder.expiry_date)},
                                {"type": "text", "text": str(days_left)}
                            ]
                        }
                    ]
                }
            }

            try:
                response = requests.post(url, json=payload, headers=headers, timeout=10)
                if response.status_code in [200, 201]:
                    return True, response.text

                # If error is not translation missing (code 132001), don't retry other languages
                err_json = response.json() if response.text else {}
                err_code = err_json.get('error', {}).get('code')
                last_error = response.text
                if err_code != 132001:
                    break
            except Exception as exc:
                last_error = str(exc)
                break

        return False, f"Meta API Error: {last_error}"
    else:
        # Direct text message payload
        message_text = format_whatsapp_message(user, app_reminder, milestone_label, days_left)
        payload = {
            "messaging_product": "whatsapp",
            "to": to_number,
            "type": "text",
            "text": {"body": message_text}
        }
        try:
            response = requests.post(url, json=payload, headers=headers, timeout=10)
            if response.status_code in [200, 201]:
                return True, response.text
            return False, f"Meta API Error ({response.status_code}): {response.text}"
        except Exception as exc:
            return False, str(exc)
