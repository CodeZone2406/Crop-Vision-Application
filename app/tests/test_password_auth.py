import asyncio
import os
import sys
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from fastapi import HTTPException
from fastapi.security import HTTPAuthorizationCredentials
from pydantic import SecretStr


APP_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(APP_DIR))
os.environ.setdefault("MONGODB_URI", "mongodb://localhost:27017")

from auth import get_current_user
from models.auth_model import Credentials, SignupCredentials
from routes.auth_routes import login, signup
from security import create_access_token, hash_password, verify_password


class PasswordAuthenticationTests(unittest.TestCase):
    def test_password_hash_is_salted_and_verifies(self) -> None:
        password = "correct horse battery staple"

        first_hash = hash_password(password)
        second_hash = hash_password(password)

        self.assertNotEqual(first_hash, second_hash)
        self.assertTrue(verify_password(password, first_hash))
        self.assertFalse(verify_password("wrong password", first_hash))

    @patch.dict(os.environ, {"AUTH_TOKEN_SECRET": "test-secret-value-that-is-at-least-32-bytes"})
    @patch("routes.auth_routes.users_collection.find_one", return_value=None)
    @patch("routes.auth_routes.users_collection.insert_one")
    @patch("routes.auth_routes.hash_password", return_value="stored-hash")
    def test_signup_normalizes_email_and_stores_only_password_hash(
        self,
        hash_password_mock: Mock,
        insert_one: Mock,
        find_one: Mock,
    ) -> None:
        credentials = SignupCredentials(
            email="Alice@Example.com",
            username="Alice Farmer",
            password=SecretStr("correct horse battery staple"),
        )

        response = asyncio.run(signup(credentials))

        self.assertEqual("alice farmer", response.username)
        self.assertEqual("bearer", response.token_type)
        find_one.assert_called_once_with(
            {
                "$or": [
                    {"username": "alice farmer"},
                    {"email": "alice@example.com"},
                    {
                        "email": {"$exists": False},
                        "username": "alice@example.com",
                    },
                ]
            },
            {"_id": 1},
        )
        document = insert_one.call_args.args[0]
        self.assertEqual("alice farmer", document["username"])
        self.assertEqual("alice@example.com", document["email"])
        self.assertEqual("stored-hash", document["password_hash"])
        self.assertNotIn("password", document)
        hash_password_mock.assert_called_once_with(
            "correct horse battery staple"
        )

    @patch.dict(os.environ, {"AUTH_TOKEN_SECRET": "test-secret-value-that-is-at-least-32-bytes"})
    @patch("auth.users_collection.find_one")
    def test_local_access_token_resolves_its_user(
        self,
        find_user: Mock,
    ) -> None:
        find_user.return_value = {
            "user_id": "local-user-id",
            "username": "alice@example.com",
        }
        credentials = HTTPAuthorizationCredentials(
            scheme="Bearer",
            credentials=create_access_token("local-user-id"),
        )

        user = get_current_user(credentials)

        self.assertEqual("local-user-id", user.user_id)
        self.assertEqual("alice@example.com", user.username)
        find_user.assert_called_once_with({"user_id": "local-user-id"})

    def test_google_sign_in_always_persists_username_and_email(self) -> None:
        claims = {
            "sub": "google-user-id",
            "email": "Alice@Example.com",
            "email_verified": True,
        }
        credentials = HTTPAuthorizationCredentials(
            scheme="Bearer",
            credentials="google-id-token",
        )

        with (
            patch.dict(os.environ, {"GOOGLE_CLIENT_ID": "google-client-id"}),
            patch(
                "auth.id_token.verify_oauth2_token",
                return_value=claims,
            ),
            patch("auth.users_collection.find_one", return_value=None),
            patch("auth.users_collection.update_one") as update_user,
        ):
            user = get_current_user(credentials)

        self.assertEqual("alice@example.com", user.username)
        self.assertEqual("alice@example.com", user.email)
        update = update_user.call_args.args[1]
        self.assertEqual(
            {
                "username": "alice@example.com",
                "email": "alice@example.com",
            },
            update["$set"],
        )
        self.assertEqual("google-user-id", update["$setOnInsert"]["user_id"])

    def test_google_sign_in_rejects_existing_email_case_insensitively(self) -> None:
        claims = {
            "sub": "google-user-id",
            "email": "alice@example.com",
            "email_verified": True,
        }
        credentials = HTTPAuthorizationCredentials(
            scheme="Bearer",
            credentials="google-id-token",
        )

        with (
            patch.dict(os.environ, {"GOOGLE_CLIENT_ID": "google-client-id"}),
            patch(
                "auth.id_token.verify_oauth2_token",
                return_value=claims,
            ),
            patch(
                "auth.users_collection.find_one",
                return_value={"_id": "existing-user"},
            ) as find_user,
            patch("auth.users_collection.update_one") as update_user,
        ):
            with self.assertRaises(HTTPException) as raised:
                get_current_user(credentials)

        self.assertEqual(409, raised.exception.status_code)
        find_user.assert_called_once_with(
            {
                "$or": [
                    {
                        "email": {
                            "$regex": "^alice@example\\.com$",
                            "$options": "i",
                        }
                    },
                    {
                        "username": {
                            "$regex": "^alice@example\\.com$",
                            "$options": "i",
                        }
                    },
                ],
                "user_id": {"$ne": "google-user-id"},
            },
            {"_id": 1},
        )
        update_user.assert_not_called()

    @patch.dict(os.environ, {"AUTH_TOKEN_SECRET": "test-secret-value-that-is-at-least-32-bytes"})
    @patch("routes.auth_routes.users_collection.find_one", return_value={"user_id": "existing"})
    def test_signup_rejects_an_existing_email(
        self,
        find_user: Mock,
    ) -> None:
        credentials = SignupCredentials(
            email="alice@example.com",
            username="Alice Farmer",
            password=SecretStr("correct horse battery staple"),
        )

        with self.assertRaises(HTTPException) as raised:
            asyncio.run(signup(credentials))

        self.assertEqual(409, raised.exception.status_code)
        find_user.assert_called_once()

    @patch.dict(os.environ, {"AUTH_TOKEN_SECRET": "test-secret-value-that-is-at-least-32-bytes"})
    @patch(
        "routes.auth_routes.users_collection.find_one",
        return_value={
            "user_id": "local-user-id",
            "username": "alice farmer",
            "email": "alice@example.com",
            "password_hash": "stored-hash",
        },
    )
    @patch("routes.auth_routes.verify_password", return_value=True)
    def test_login_returns_access_token_for_valid_password(
        self,
        verify_password_mock: Mock,
        find_user: Mock,
    ) -> None:
        credentials = Credentials(
            email="Alice@Example.com",
            password=SecretStr("correct horse battery staple"),
        )

        response = asyncio.run(login(credentials))

        self.assertEqual("alice farmer", response.username)
        self.assertTrue(response.access_token.startswith("cv1."))
        verify_password_mock.assert_called_once_with(
            "correct horse battery staple",
            "stored-hash",
        )
        find_user.assert_called_once_with(
            {
                "$or": [
                    {"email": "alice@example.com"},
                    {
                        "email": {"$exists": False},
                        "username": "alice@example.com",
                    },
                ]
            }
        )


if __name__ == "__main__":
    unittest.main()
