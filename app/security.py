import base64
import binascii
import hashlib
import hmac
import os
import secrets
import uuid

from itsdangerous import URLSafeTimedSerializer

PASSWORD_HASH_ITERATIONS = 600_000
PASSWORD_SALT_BYTES = 16
PASSWORD_HASH_BYTES = 32
ACCESS_TOKEN_MAX_AGE_SECONDS = 3600
LOCAL_TOKEN_PREFIX = "cv1."
LOCAL_TOKEN_SALT = "crop-vision-local-access"
REFRESH_TOKEN_BYTES = 48
REFRESH_TOKEN_MAX_AGE_SECONDS = 30 * 24 * 60 * 60  # 30 days


def _encode_bytes(value: bytes) -> str:
    return base64.urlsafe_b64encode(value).decode("ascii").rstrip("=")


def _decode_bytes(value: str) -> bytes:
    return base64.urlsafe_b64decode(value + "=" * (-len(value) % 4))


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(PASSWORD_SALT_BYTES)
    digest = hashlib.pbkdf2_hmac(
        "sha256",
        password.encode("utf-8"),
        salt,
        PASSWORD_HASH_ITERATIONS,
        dklen=PASSWORD_HASH_BYTES,
    )
    return (
        f"pbkdf2_sha256${PASSWORD_HASH_ITERATIONS}"
        f"${_encode_bytes(salt)}${_encode_bytes(digest)}"
    )


def verify_password(password: str, encoded_hash: str) -> bool:
    try:
        algorithm, iteration_text, salt_text, expected_text = encoded_hash.split("$")
        if algorithm != "pbkdf2_sha256":
            return False
        iterations = int(iteration_text)
        if iterations < 1:
            return False
        salt = _decode_bytes(salt_text)
        expected = _decode_bytes(expected_text)
    except (ValueError, TypeError, binascii.Error):
        return False

    if not salt or not expected:
        return False

    actual = hashlib.pbkdf2_hmac(
        "sha256",
        password.encode("utf-8"),
        salt,
        iterations,
        dklen=len(expected),
    )
    return hmac.compare_digest(actual, expected)


def get_token_serializer() -> URLSafeTimedSerializer:
    secret = os.getenv("AUTH_TOKEN_SECRET")
    if not secret or len(secret.encode("utf-8")) < 32:
        raise RuntimeError(
            "AUTH_TOKEN_SECRET must be set to a random secret of at least 32 bytes."
        )
    return URLSafeTimedSerializer(secret, salt=LOCAL_TOKEN_SALT)


def create_access_token(user_id: str) -> str:
    serializer = get_token_serializer()
    signed_token = serializer.dumps({"sub": user_id, "type": "local"})
    return f"{LOCAL_TOKEN_PREFIX}{signed_token}"


def create_refresh_token() -> str:
    return secrets.token_urlsafe(REFRESH_TOKEN_BYTES)


def hash_refresh_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def create_session_id() -> str:
    return str(uuid.uuid4())
