# Crop Vision Streamlit UI

This is a separate Streamlit interface for the FastAPI image-analysis service.
The project-level `.streamlit/config.toml` sets a high-contrast dark theme for
the interface.

## Run

From the project root, start the FastAPI server in one terminal:

```powershell
.\venv\Scripts\fastapi.exe dev app\main.py
```

In another terminal, install the UI dependencies and launch Streamlit:

```powershell
.\venv\Scripts\python.exe -m pip install -r streamlit_ui\requirements.txt
.\venv\Scripts\python.exe -m streamlit run streamlit_ui\app.py
```

The UI connects to `http://127.0.0.1:8000` by default. Change the FastAPI
server URL in the sidebar, or set `NETRA_API_URL` before starting Streamlit.
The history tab reads saved analyses from the FastAPI database.

## Signup and login

The sign-in screen supports username, email, and password signup, plus login
with email and password. Usernames and emails are normalized to lowercase and
must be unique. Use a password of at least 12 characters. The FastAPI backend
also needs `AUTH_TOKEN_SECRET` in the root `.env`; generate one with
`python -c "import secrets; print(secrets.token_urlsafe(48))"`.

Google sign-in is optional. Signup and login use the same Google OIDC button;
the first successful sign-in creates the user's database record. Configure
Google as the default OIDC provider in the project's ignored
`.streamlit/secrets.toml`:

```toml
[auth]
redirect_uri = "http://localhost:8501/oauth2callback"
cookie_secret = "a-long-random-secret"
expose_tokens = ["id"]
client_id = "your-google-oauth-client-id"
client_secret = "your-google-oauth-client-secret"
server_metadata_url = "https://accounts.google.com/.well-known/openid-configuration"
```

Set the same `client_id` as `GOOGLE_CLIENT_ID` in the root `.env` file. Add
`http://localhost:8501/oauth2callback` as an authorized redirect URI in Google
Cloud Console. For deployment, use the public HTTPS callback URL in both
places, and keep `secrets.toml` and `.env` out of source control.
Google and email/password accounts are not automatically linked when they
share an email address.
