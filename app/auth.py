import os
import re
from datetime import datetime, timezone
from typing import Annotated, Any

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from google.auth.exceptions import GoogleAuthError
from google.auth.transport.requests import Request as GoogleAuthRequest
from google.oauth2 import id_token
from itsdangerous import BadSignature
from pymongo.errors import DuplicateKeyError

from config.database import users_collection
from models.user_model import UserRecord
from security import (
    ACCESS_TOKEN_MAX_AGE_SECONDS,
    LOCAL_TOKEN_PREFIX,
    get_token_serializer,
)


bearer_scheme = HTTPBearer(auto_error=False)


def get_local_user(token: str) -> UserRecord:
    try:
        serializer = get_token_serializer()
    except RuntimeError as error:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(error),
        ) from error

    try:
        claims = serializer.loads(
            token[len(LOCAL_TOKEN_PREFIX):],
            max_age=ACCESS_TOKEN_MAX_AGE_SECONDS,
        )
    except BadSignature:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="The access token is invalid or expired.",
            headers={"WWW-Authenticate": "Bearer"},
        ) from None

    user_id = claims.get("sub") if isinstance(claims, dict) else None
    if (
        not isinstance(user_id, str)
        or not user_id
        or claims.get("type") != "local"
    ):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="The access token is invalid.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    user_document = users_collection.find_one({"user_id": user_id})
    if user_document is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="The account for this access token no longer exists.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    return UserRecord.model_validate(user_document)


def get_current_user(
    credentials: Annotated[
        HTTPAuthorizationCredentials | None,
        Depends(bearer_scheme),
    ],
) -> UserRecord:
    if credentials is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication is required.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    if credentials.credentials.startswith(LOCAL_TOKEN_PREFIX):
        return get_local_user(credentials.credentials)

    client_id = os.getenv("GOOGLE_CLIENT_ID")
    if not client_id:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Google authentication is not configured on the API.",
        )

    try:
        claims: dict[str, Any] = id_token.verify_oauth2_token(
            credentials.credentials,
            GoogleAuthRequest(),
            audience=client_id,
        ) # pyright: ignore[reportAssignmentType]
    except ValueError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="The Google identity token is invalid or expired.",
            headers={"WWW-Authenticate": "Bearer"},
        ) from None
    except GoogleAuthError:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Google identity verification is temporarily unavailable.",
        ) from None

    user_id = claims.get("sub")
    email = claims.get("email")
    if (
        not isinstance(user_id, str)
        or not user_id
        or not isinstance(email, str)
        or not email
        or claims.get("email_verified") is not True
    ):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="The Google account has no verified email identity.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    username = email.strip().casefold()          
    display_name = claims.get("name") or username
    now = datetime.now(timezone.utc)
    existing_account = users_collection.find_one(
    {
        "$or": [
            {"email": username},
            {"username": username},
        ],
        "user_id": {"$ne": user_id},
    },
    {"_id": 1},
    )   
    if existing_account:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                "An account already uses this email with password sign-in. "
                "Automatic account linking is disabled."
            ),
        )

    try:
        users_collection.update_one(
            {"user_id": user_id},
            {
                "$set": {
                    "username": username,
                    "email": username,
                    "display_name": display_name,
                },
                "$setOnInsert": {
                    "user_id": user_id,
                    "created_at": now,
                },
            },
            upsert=True,
        )
    except DuplicateKeyError:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                "An account already uses this email with password sign-in. "
                "Automatic account linking is disabled."
            ),
        ) from None

    return UserRecord(
        user_id=user_id,
        username=username,
        email=username,
        created_at=now,
    )
