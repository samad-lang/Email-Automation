import os
import asyncio
from typing import Dict
from fastapi import APIRouter
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from dotenv import load_dotenv
from app.db import users_collection as _users_collection_factory, get_db
from app.utils import (
    build_credentials,
    build_reply_raw,
    classify_personal_email,
    generate_gemini_reply,
)

router = APIRouter()

env_path = os.path.join(os.path.dirname(os.path.dirname(__file__)), ".env")
load_dotenv(dotenv_path=env_path)

_tasks: Dict[str, asyncio.Task] = {}


def _extract_plain_text(payload: dict) -> str:
    import base64

    if not payload:
        return ""

    def _decode(part: dict) -> str:
        data = part.get("body", {}).get("data")
        if not data:
            return ""
        decoded = base64.urlsafe_b64decode(data.encode("UTF-8")).decode("UTF-8", errors="ignore")
        return decoded

    mime_type = payload.get("mimeType", "")
    if mime_type == "text/plain":
        return _decode(payload)

    parts = payload.get("parts", [])
    for part in parts:
        part_mime = part.get("mimeType", "")
        if part_mime == "text/plain":
            return _decode(part)
    return _decode(payload)

async def _loop_for_user(user_email: str):
    coll = _users_collection_factory()
    user = coll.find_one({"email": user_email})
    if not user:
        return
    creds: Credentials = build_credentials(user)
    service = build("gmail", "v1", credentials=creds)
    replied_coll = get_db()["replied_messages"]

    while True:
        try:
            results = service.users().messages().list(
                userId="me",
                q="is:unread -category:promotions -category:social",
                maxResults=5,
            ).execute()
            messages = results.get("messages", [])

            if not messages:
                await asyncio.sleep(30)
                continue

            for msg in messages:
                msg_id = msg.get("id")
                if not msg_id:
                    continue

                if replied_coll.find_one({"email": user_email, "message_id": msg_id}):
                    service.users().messages().modify(
                        userId="me", id=msg_id, body={"removeLabelIds": ["UNREAD"]}
                    ).execute()
                    continue

                msg_data = service.users().messages().get(userId="me", id=msg["id"]).execute()
                thread_id = msg_data.get("threadId")
                payload = msg_data.get("payload", {})
                headers = payload.get("headers", [])
                subject = next((h.get("value") for h in headers if h.get("name") == "Subject"), "(No Subject)")
                sender = next((h.get("value") for h in headers if h.get("name") == "From"), "Unknown Sender")
                message_id = None
                for header in headers:
                    name = header.get("name")
                    if name and name.lower() == "message-id":
                        message_id = header.get("value")
                        break
                body_text = _extract_plain_text(payload) or msg_data.get("snippet", "")

                if not classify_personal_email(body_text):
                    replied_coll.update_one(
                        {"email": user_email, "message_id": msg_id},
                        {"$set": {"email": user_email, "message_id": msg_id}},
                        upsert=True,
                    )
                    service.users().messages().modify(
                        userId="me", id=msg_id, body={"removeLabelIds": ["UNREAD"]}
                    ).execute()
                    continue

                reply_text = generate_gemini_reply(body_text)

                raw = build_reply_raw(sender, subject, message_id, reply_text)
                service.users().messages().send(
                    userId="me",
                    body={"raw": raw, "threadId": thread_id},
                ).execute()
                service.users().messages().modify(
                    userId="me", id=msg_id, body={"removeLabelIds": ["UNREAD"]}
                ).execute()
                replied_coll.update_one(
                    {"email": user_email, "message_id": msg_id},
                    {"$set": {"email": user_email, "message_id": msg_id}},
                    upsert=True,
                )

            await asyncio.sleep(30)
        except asyncio.CancelledError:
            break
        except Exception:
            await asyncio.sleep(30)

@router.post("/start")
async def start_monitoring(email: str):
    if email in _tasks and not _tasks[email].done():
        return {"status": "already_running"}
    task = asyncio.create_task(_loop_for_user(email))
    _tasks[email] = task
    return {"status": "started"}

@router.post("/stop")
async def stop_monitoring(email: str):
    task = _tasks.get(email)
    if not task or task.done():
        return {"status": "not_running"}
    task.cancel()
    try:
        await task
    except asyncio.CancelledError:
        pass
    return {"status": "stopped"}

@router.get("/status")
async def status(email: str):
    task = _tasks.get(email)
    if not task:
        return {"status": "not_started"}
    if task.done():
        return {"status": "stopped"}
    return {"status": "running"}
