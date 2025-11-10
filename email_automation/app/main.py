import os
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
import uvicorn
from dotenv import load_dotenv

# Ensure .env loads regardless of CWD
env_path = os.path.join(os.path.dirname(os.path.dirname(__file__)), ".env")
load_dotenv(dotenv_path=env_path)

app = FastAPI(title="Email Automation API")

# Routers
from app.routes import auth, gmail_bot  # noqa: E402
app.include_router(auth.router, prefix="/auth", tags=["auth"])
app.include_router(gmail_bot.router, prefix="/gmail", tags=["gmail"])

# CORS (allow local dev and tools like Swagger/Thunder/Frontend)
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost",
        "http://localhost:8000",
        "http://127.0.0.1",
        "http://127.0.0.1:8000",
        "*",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

@app.get("/")
async def home():
    return {"message": "Email Automation API running"}


if __name__ == "__main__":
    uvicorn.run("app.main:app", host="0.0.0.0", port=8000, reload=True)
