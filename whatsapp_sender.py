import time
import logging

import requests

import config

logger = logging.getLogger(__name__)


class WhatsAppSender:
    def __init__(self, phone_number_id=None, access_token=None, api_version=None):
        self.phone_number_id = phone_number_id or config.WA_PHONE_NUMBER_ID
        self.access_token = access_token or config.WA_ACCESS_TOKEN
        self.api_base = config.WA_API_BASE

    @property
    def _url(self):
        return f"{self.api_base}/{self.phone_number_id}/messages"

    @property
    def _headers(self):
        return {
            "Authorization": f"Bearer {self.access_token}",
            "Content-Type": "application/json",
        }

    def send_message(self, to_phone, message_text):
        payload = {
            "messaging_product": "whatsapp",
            "recipient_type": "individual",
            "to": to_phone,
            "type": "text",
            "text": {
                "preview_url": False,
                "body": message_text,
            },
        }

        try:
            resp = requests.post(self._url, headers=self._headers, json=payload, timeout=20)
            data = resp.json()

            if resp.status_code == 200 or resp.status_code == 201:
                wa_msg_id = data.get("messages", [{}])[0].get("id", "")
                logger.info(f"  ✓ Sent to {to_phone} — msg_id: {wa_msg_id}")
                return {"success": True, "wa_message_id": wa_msg_id}
            else:
                error = data.get("error", {})
                error_msg = error.get("message", str(data))
                error_code = error.get("code", resp.status_code)
                logger.warning(f"  ✗ Failed {to_phone}: [{error_code}] {error_msg}")
                return {
                    "success": False,
                    "error_code": error_code,
                    "error_message": error_msg,
                }

        except requests.exceptions.RequestException as e:
            logger.error(f"  ✗ Network error for {to_phone}: {e}")
            return {"success": False, "error_code": 0, "error_message": str(e)}

    def send_to_pending_leads(self, database, limit=10):
        daily_count = database.get_daily_message_count()
        remaining = config.MAX_MESSAGES_PER_DAY - daily_count
        if remaining <= 0:
            logger.info(f"Daily message cap reached ({config.MAX_MESSAGES_PER_DAY}). Skipping.")
            return 0

        send_limit = min(limit, remaining)
        leads = database.get_pending_leads(limit=send_limit)
        if not leads:
            logger.info("No pending leads to contact.")
            return 0

        template = config.MESSAGE_TEMPLATES.get(config.MESSAGE_LANGUAGE, config.MESSAGE_TEMPLATES["en"])
        sent = 0

        for lead in leads:
            lid = lead["id"]
            phone = lead["phone_number"]
            company = lead.get("company_name") or "your company"

            message = template

            result = self.send_message(phone, message)
            if result["success"]:
                database.update_lead_status(
                    lid, "contacted",
                    wa_message_id=result.get("wa_message_id"),
                    notes=message,
                )
                sent += 1
            else:
                err = result.get("error_message", "")
                err_code = result.get("error_code", 0)
                # 63016 = blocked, 63028 = not on WhatsApp, 63003 = invalid number
                if err_code in (63016, 63028, 63003, 131047):
                    database.update_lead_status(lid, "invalid", notes=err)
                else:
                    database.update_lead_status(lid, "error", notes=err)

            # Respect message interval
            if sent < len(leads):
                time.sleep(config.MESSAGE_INTERVAL_SECONDS)

        logger.info(f"Sent {sent} messages this round.")
        return sent
