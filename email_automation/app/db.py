import os
from typing import Optional
from dotenv import load_dotenv
from pymongo import MongoClient

# Load .env regardless of CWD
env_path = os.path.join(os.path.dirname(os.path.dirname(__file__)), ".env")
load_dotenv(dotenv_path=env_path)

_client: Optional[MongoClient] = None

def get_client() -> MongoClient:
    global _client
    if _client is None:
        mongo_uri = os.getenv("MONGO_URI")
        if not mongo_uri:
            raise RuntimeError("MONGO_URI is not set in environment")
        _client = MongoClient(mongo_uri)
    return _client

def get_db():
    mongo_db = os.getenv("MONGO_DB")
    if not mongo_db:
        raise RuntimeError("MONGO_DB is not set in environment")
    return get_client()[mongo_db]

def users_collection():
    return get_db()["users"]
