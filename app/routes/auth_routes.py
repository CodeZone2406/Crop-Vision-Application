import uuid
from datetime import UTC, datetime

from config.database import users_collection
from fastapi import APIRouter, HTTPException, Response, status
from fastapi.concurrency import run_in_threadpool
from models.auth_model import (
    AccessTokenResponse,
    Credentials,
    SignupCredentials,
)
from models.user_model import UserRecord
from pymongo.errors import DuplicateKeyError
from security import (
    ACCESS_TOKEN_MAX_AGE_SECONDS,
    REFRESH_TOKEN_MAX_AGE_SECONDS,
    create_access_token,
    get_token_serializer,
    hash_password,
    verify_password,
)
from services.session_service import create_auth_session

router = APIRouter(prefix="/auth", tags=["Authentication"])


def _normalize_email(email: str) -> str:
    return email.strip().casefold()


def _normalize_username(username: str) -> str:
    return username.strip().casefold()


def _require_token_configuration() -> None:
    try:
        get_token_serializer()
    except RuntimeError as error:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(error),
        ) from error


@router.post(
    "/signup",
    response_model=AccessTokenResponse,
    status_code=status.HTTP_201_CREATED,
)
async def signup(
    credentials: SignupCredentials, response: Response
) -> AccessTokenResponse:
    _require_token_configuration()
    username = _normalize_username(credentials.username)
    email = _normalize_email(str(credentials.email))
    duplicate = await run_in_threadpool(
        users_collection.find_one,
        {
            "$or": [
                {"username": username},
                {"email": email},
                {"email": {"$exists": False}, "username": email},
            ]
        },
        {"_id": 1},
    )
    if duplicate:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                "The username or email is already in use. "
                "Sign in with the method used to create the account."
            ),
        )

    user_id = uuid.uuid4().hex
    access_token = create_access_token(user_id)
    password_hash = await run_in_threadpool(
        hash_password,
        credentials.password.get_secret_value(),
    )
    now = datetime.now(UTC)
    user = UserRecord(
        user_id=user_id,
        username=username,
        email=email,
        created_at=now,
    )
    document = user.model_dump()
    document["password_hash"] = password_hash

    try:
        await run_in_threadpool(users_collection.insert_one, document)
        refresh_token, _ = await run_in_threadpool(create_auth_session, user_id)
        response.set_cookie(
            key="crop_vision_refresh",
            value=refresh_token,
            httponly=True,
            secure=False,
            samesite="lax",
            max_age=REFRESH_TOKEN_MAX_AGE_SECONDS,
            path="/",
        )
    except DuplicateKeyError:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                "The username or email is already in use. "
                "Sign in with the method used to create the account."
            ),
        ) from None

    return AccessTokenResponse(
        access_token=access_token,
        expires_in=ACCESS_TOKEN_MAX_AGE_SECONDS,
        username=username,
    )


@router.post("/login", response_model=AccessTokenResponse)
async def login(credentials: Credentials, response: Response) -> AccessTokenResponse:
    _require_token_configuration()
    email = _normalize_email(str(credentials.email))
    user = await run_in_threadpool(
        users_collection.find_one,
        {
            "$or": [
                {"email": email},
                {"email": {"$exists": False}, "username": email},
            ]
        },
    )
    password = credentials.password.get_secret_value()
    encoded_hash = user.get("password_hash") if user else None
    if not isinstance(encoded_hash, str):
        await run_in_threadpool(hash_password, password)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    password_matches = await run_in_threadpool(
        verify_password,
        password,
        encoded_hash,
    )
    if not password_matches:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    if user.get("email") != email:  # pyright: ignore[reportOptionalMemberAccess]
        await run_in_threadpool(
            users_collection.update_one,
            {"user_id": user["user_id"]},  # pyright: ignore[reportOptionalSubscript]
            {"$set": {"email": email}},
        )
        
    
    refresh_token, _ = await run_in_threadpool(
        create_auth_session,
        user["user_id"], # pyright: ignore[reportOptionalSubscript]
    )
    
    response.set_cookie(
        key="crop_vision_refresh",
        value=refresh_token,
        httponly=True,
        secure=False,
        samesite="lax",
        max_age=REFRESH_TOKEN_MAX_AGE_SECONDS,
        path="/",
    )

    return AccessTokenResponse(
        access_token=create_access_token(user["user_id"]),  # pyright: ignore[reportOptionalSubscript]
        expires_in=ACCESS_TOKEN_MAX_AGE_SECONDS,
        username=user["username"],  # pyright: ignore[reportOptionalSubscript]
    )
