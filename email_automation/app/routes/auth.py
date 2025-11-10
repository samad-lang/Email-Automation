import os
from pathlib import Path
from fastapi import APIRouter, Request
from fastapi.responses import RedirectResponse
from dotenv import load_dotenv
from app.db import users_collection as _users_collection_factory
from app.utils import parse_scopes, save_tokens

router = APIRouter()

# Load .env (supports either project root or app directory)
ROUTE_DIR = Path(__file__).resolve().parent
APP_DIR = ROUTE_DIR.parent
ROOT_DIR = APP_DIR.parent

env_candidates = [ROOT_DIR / ".env", APP_DIR / ".env"]
for candidate in env_candidates:
    if candidate.exists():
        load_dotenv(dotenv_path=candidate, override=False)

os.environ["OAUTHLIB_INSECURE_TRANSPORT"] = "1"

CLIENT_ID = os.getenv("CLIENT_ID")
CLIENT_SECRET = os.getenv("CLIENT_SECRET")
REDIRECT_URI = os.getenv("REDIRECT_URI")
SCOPES = parse_scopes(os.getenv("SCOPES"))


def _build_flow():
    from google_auth_oauthlib.flow import Flow
    return Flow.from_client_config(
        {
            "web": {
                "client_id": CLIENT_ID,
                "project_id": "gmail-autoresponder",
                "auth_uri": "https://accounts.google.com/o/oauth2/auth",
                "token_uri": "https://oauth2.googleapis.com/token",
                "auth_provider_x509_cert_url": "https://www.googleapis.com/oauth2/v1/certs",
                "client_secret": CLIENT_SECRET,
                "redirect_uris": [REDIRECT_URI],
            }
        },
        scopes=SCOPES,
    )


def _generate_auth_url() -> str:
    flow = _build_flow()
    flow.redirect_uri = REDIRECT_URI
    auth_url, _ = flow.authorization_url(
        prompt="consent",
        access_type="offline",
        include_granted_scopes="true",
    )
    return auth_url


@router.get("/login")
def login(request: Request, mode: str = "redirect"):
    """Generate Google OAuth consent URL.

    mode="redirect" (default) returns an HTTP redirect response.
    mode="json" returns the URL in JSON for copy/paste into a browser.
    """

    if not CLIENT_ID or not CLIENT_SECRET or not REDIRECT_URI:
        raise RuntimeError("CLIENT_ID/CLIENT_SECRET/REDIRECT_URI must be set in .env")

    auth_url = _generate_auth_url()

    if mode == "json":
        return {"auth_url": auth_url}

    return RedirectResponse(auth_url)


@router.get("/login-url")
def login_url():
    """JSON mode: returns a fully copy-pasteable auth URL."""
    if not CLIENT_ID or not CLIENT_SECRET or not REDIRECT_URI:
        raise RuntimeError("CLIENT_ID/CLIENT_SECRET/REDIRECT_URI must be set in .env")

    auth_url = _generate_auth_url()
    return {"auth_url": auth_url}


def _handle_callback(request: Request):
    flow = _build_flow()
    flow.redirect_uri = REDIRECT_URI  # set once here
    flow.fetch_token(authorization_response=str(request.url))  # do NOT pass redirect_uri again
    credentials = flow.credentials

    from googleapiclient.discovery import build
    service = build("gmail", "v1", credentials=credentials)
    profile = service.users().getProfile(userId="me").execute()
    user_email = profile["emailAddress"]

    coll = _users_collection_factory()
    save_tokens(coll, user_email, credentials)

    return {"message": f"Authorization successful for {user_email}"}




@router.get("/oauth2callback")
def oauth2callback(request: Request):
    try:
        return _handle_callback(request)
    except Exception as e:
        return {"error": str(e)}


@router.get("/callback")
def gmail_callback(request: Request):
    try:
        return _handle_callback(request)
    except Exception as e:
        return {"error": str(e)}
