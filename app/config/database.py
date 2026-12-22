import os

from dotenv import load_dotenv
from pymongo import MongoClient

load_dotenv()

mongodb_uri = os.getenv("MONGODB_URI")
if not mongodb_uri:
    raise RuntimeError("MONGODB_URI is not set in the environment.")

client = MongoClient(mongodb_uri)
db = client["netra_vision_db"]
analysis_collection = db["analysis"]
images_collection = db["images"]
users_collection = db["users"]
sessions_collection = db["auth_sessions"]

def init_db():
    images_collection.create_index("image_id", unique=True)
    analysis_collection.create_index("analysis_id")
    users_collection.create_index("user_id", unique=True)
    users_collection.create_index("username", unique=True)
    users_collection.create_index(
        "email",
        unique=True,
        partialFilterExpression={"email": {"$type": "string"}},
    )
    sessions_collection.create_index("session_id", unique=True)
    sessions_collection.create_index("token_hash", unique=True)
    sessions_collection.create_index("user_id")
    sessions_collection.create_index(
        "expires_at",
        expireAfterSeconds=0,
    )
    print("Database indexes initialized successfully")
