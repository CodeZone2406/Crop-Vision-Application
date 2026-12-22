from datetime import UTC, datetime, timedelta

from config.database import sessions_collection
from models.auth_session_model import AuthSession
from pymongo import ReturnDocument
from security import (
    REFRESH_TOKEN_MAX_AGE_SECONDS,
    create_refresh_token,
    create_session_id,
    hash_refresh_token,
)


def create_auth_session(user_id: str) -> tuple[str, AuthSession]:
    """
    Create a new authentication session.

    Returns:
        tuple:
            - Raw refresh token (sent to the browser).
            - AuthSession model (stored in MongoDB).
    """
    
    refresh_token = create_refresh_token()
    
    session = AuthSession(
        session_id=create_session_id(),
        user_id=user_id,
        token_hash=hash_refresh_token(refresh_token),
        created_at=datetime.now(UTC),
        expires_at=datetime.now(UTC) + timedelta(seconds=REFRESH_TOKEN_MAX_AGE_SECONDS),
    )
    sessions_collection.insert_one(session.model_dump())
    
    return refresh_token, session 


def validate_refresh_token(token: str) -> AuthSession | None:
    """
    Validate a refresh token against MongoDB.

    Returns:
        AuthSession if the token belongs to a valid session.
        None if the token is invalid, expired, or revoked.
    """
    
    token_hash = hash_refresh_token(token)
    
    session_data = sessions_collection.find_one({
        "token_hash": token_hash,
        "revoked_at": None,
        "expires_at": {"$gt": datetime.now(UTC)},
    })
    
    if session_data is None:
        return None
    
    return AuthSession.model_validate(session_data)

def rotate_refresh_token(old_token: str) -> tuple[str, AuthSession] | None:
    """
    Validate an existing refresh token and rotate it.

    Returns:
        New refresh token and updated session.
        None if the old token is invalid.
    """

    old_token_hash = hash_refresh_token(old_token)
    
    now = datetime.now(UTC)
    
    new_refresh_token = create_refresh_token()
    new_token_hash = hash_refresh_token(new_refresh_token)
    
    new_expires_at = now + timedelta(
        seconds=REFRESH_TOKEN_MAX_AGE_SECONDS
    )
    
    updated_session = sessions_collection.find_one_and_update({
        "token_hash": old_token_hash,
        "revoked_at": None,
        "expires_at": {"$gt": now}
    }, {
        "$set": {
            "token_hash": new_token_hash,
            "expires_at": new_expires_at,
        }
    }, return_document=ReturnDocument.AFTER,)
    
    if updated_session is None:
        return None
    
    session = AuthSession.model_validate(updated_session)
    
    return new_refresh_token, session

def revoke_auth_session(token: str) -> bool:
    """
    Revoke an authentication session using its refresh token.

    Returns:
        True if a session was revoked.
        False if the token was invalid or already revoked.
    """
    
    token_hash = hash_refresh_token(token)
    
    result = sessions_collection.update_one({
        "token_hash": token_hash,
        "revoked_at": None,
    }, {
        "$set": {
            "revoked_at": datetime.now(UTC)
        }
    },)
    
    return result.modified_count == 1