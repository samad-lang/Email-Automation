import os
import re
import base64
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional
from email.utils import parseaddr
from functools import lru_cache
from dotenv import load_dotenv
from google.oauth2.credentials import Credentials

# Load .env regardless of CWD
env_path = os.path.join(os.path.dirname(os.path.dirname(__file__)), ".env")
load_dotenv(dotenv_path=env_path)


def parse_scopes(raw: Optional[str]) -> List[str]:
    if not raw:
        return []
    if "," in raw:
        parts = [p.strip() for p in raw.split(",")]
    else:
        parts = [p.strip() for p in raw.split()]
    return [p for p in parts if p]


def save_tokens(coll, email: str, credentials: Credentials) -> None:
    token_expiry = None
    if credentials.expiry:
        token_expiry = credentials.expiry
    elif credentials.token:
        token_expiry = datetime.utcnow() + timedelta(hours=1)

    coll.update_one(
        {"email": email},
        {
            "$set": {
                "email": email,
                "access_token": credentials.token,
                "refresh_token": credentials.refresh_token,
                "token_uri": credentials.token_uri,
                "client_id": credentials.client_id,
                "client_secret": credentials.client_secret,
                "scopes": credentials.scopes,
                "token_expiry": token_expiry,
            }
        },
        upsert=True,
    )


def build_credentials(doc: Dict[str, Any]) -> Credentials:
    return Credentials(
        token=doc.get("access_token"),
        refresh_token=doc.get("refresh_token"),
        token_uri=doc.get("token_uri"),
        client_id=doc.get("client_id"),
        client_secret=doc.get("client_secret"),
        scopes=doc.get("scopes"),
    )


def is_personal_email(headers: List[Dict[str, str]], subject: str) -> bool:
    name_to_value = {h.get("name", "").lower(): h.get("value", "") for h in headers}
    from_value = name_to_value.get("from", "").lower()
    if "list-unsubscribe" in name_to_value:
        return False
    if "noreply" in from_value or "no-reply" in from_value:
        return False
    lowered = subject.lower()
    skip_words = ["newsletter", "promotion", "sale", "unsubscribe", "receipt", "invoice"]
    if any(w in lowered for w in skip_words):
        return False
    return True


def build_reply_raw(to_email: str, subject: str, message_id: Optional[str], body: str) -> str:
    reply_subject = subject if subject.lower().startswith("re:") else f"Re: {subject}"
    _, email_addr = parseaddr(to_email)
    recipient = email_addr or to_email

    headers = [
        f"To: {recipient}",
        f"Subject: {reply_subject}",
        'Content-Type: text/plain; charset="UTF-8"',
        "MIME-Version: 1.0",
    ]
    if message_id:
        headers.append(f"In-Reply-To: {message_id}")
        headers.append(f"References: {message_id}")

    raw = "\r\n".join(headers) + "\r\n\r\n" + body
    return base64.urlsafe_b64encode(raw.encode("utf-8")).decode("utf-8")


@lru_cache(maxsize=1)
def _get_gemini_model():
    from google import generativeai as genai

    api_key = os.getenv("GEMINI_API_KEY")
    if not api_key:
        raise RuntimeError("GEMINI_API_KEY is not set in environment")
    genai.configure(api_key=api_key)
    return genai.GenerativeModel("gemini-2.5-flash")


def classify_personal_email(text: str) -> bool:
    if not text:
        return False

    prompt = (
        "You are an intelligent email classifier. "
        "If the email sounds personal (written by a human, not marketing or automated), respond only with 'YES'. "
        "Otherwise, respond only with 'NO'.\n\n"
        f"Email:\n{text}\n"
    )
    try:
        model = _get_gemini_model()
        result = model.generate_content(prompt)
        return "YES" in (result.text or "").strip().upper()
    except Exception:
        return False


def generate_gemini_reply(text: str) -> str:
    fallback = "Hi! Thanks for your message."
    if not text:
        return fallback

    prompt = (
        "You are an intelligent email assistant. "
        "Write one natural, polite, and concise human reply to this email. "
        "Avoid placeholders like [Your Name] or [Sender's Name]. "
        "Do not add extra options or formatting.\n\n"
        f"Email:\n{text}\n"
    )
    try:
        model = _get_gemini_model()
        result = model.generate_content(prompt)
        cleaned = re.sub(r"[*_#>`]", "", (result.text or "").strip())
        return cleaned or fallback
    except Exception:
        return fallback

