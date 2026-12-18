import re

from pydantic import BaseModel, EmailStr, Field, SecretStr, field_validator


PASSWORD_PATTERN = re.compile(
    r"^(?=.*[a-z])(?=.*[A-Z])(?=.*\d)(?=.*[^a-zA-Z0-9]).+$"
)


class Credentials(BaseModel):
    email: EmailStr
    password: SecretStr = Field(min_length=1, max_length=128)


class SignupCredentials(Credentials):
    username: str = Field(min_length=1, max_length=64)
    password: SecretStr = Field(min_length=12, max_length=128)

    @field_validator("username")
    @classmethod
    def normalize_username(cls, value: str) -> str:
        normalized = value.strip()
        if not normalized:
            raise ValueError("Username cannot be empty.")
        return normalized

    @field_validator("password")
    @classmethod
    def validate_password(cls, value: SecretStr) -> SecretStr:
        if PASSWORD_PATTERN.fullmatch(value.get_secret_value()) is None:
            raise ValueError(
                "Password must include a lowercase letter, an uppercase letter, "
                "a digit, and a special character."
            )
        return value


class AccessTokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int
    username: str
