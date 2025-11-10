# Email Automation Backend (FastAPI + Gmail + Gemini + MongoDB)

A production-ready, multi-user Gmail auto-reply backend built with FastAPI. Uses Google OAuth 2.0 for authentication, polls Gmail for unread messages, filters out newsletters/promotions, and replies using Gemini 2.5.

## Project Structure

```
email_automation/
├── app/
│   ├── main.py
│   ├── db.py
│   ├── utils.py
│   └── routes/
│       ├── auth.py
│       └── gmail_bot.py
├── .env
├── requirements.txt
└── README.md
```

## Setup

1. Python 3.10+
2. Create virtualenv and install deps:

```bash
pip install -r requirements.txt
```

3. Create `.env` at repo root:

```env
CLIENT_ID=
CLIENT_SECRET=
REDIRECT_URI=http://localhost:8000/auth/callback
GEMINI_API_KEY=
SCOPES=https://www.googleapis.com/auth/gmail.modify
MONGO_URI=
MONGO_DB=
```

4. Run the server:

```bash
uvicorn app.main:app --reload
```

5. Auth flow:
- Visit `http://localhost:8000/auth/login`
- Consent and get redirected to `/auth/callback`
- Tokens are stored in MongoDB under `users` collection

6. Start Gmail monitoring:
- `POST /gmail/start?email=YOUREMAIL@example.com`
- `POST /gmail/stop?email=YOUREMAIL@example.com`
- `GET /gmail/status?email=YOUREMAIL@example.com`

## Notes
- Replies are sent on the same thread using `threadId` and appropriate headers.
- Filters out newsletters/promotions via simple heuristics and Gmail categories.
- All external calls wrapped with try/except in the bot loop for resilience.
- Designed for multi-user: each user gets a separate background task.

