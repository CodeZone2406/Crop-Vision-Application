# Crop Vision

Crop Vision is an AI-powered crop health analysis application. Upload one or
more plant images to receive a crop identification, health assessment, disease
findings, and treatment recommendations.

The project includes a FastAPI backend and a separate Streamlit interface.
Analysis is provided by Gemini or OpenAI, and MongoDB stores image metadata and
analysis history.

## Features

- Upload and analyze a single image or a batch of images.
- View disease findings, severity, and recommended next steps.
- Browse saved analyses in the Streamlit sidebar and download results as JSON.
- Accept JPEG and PNG images up to 15 MB each.

## Requirements

- Python 3.12 (the project virtual environment currently uses Python 3.12).
- A reachable MongoDB database.
- An API key and supported vision model for the selected provider.

## Setup

Run these commands from the repository root in PowerShell:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
python -m pip install -r streamlit_ui\requirements.txt
```

Create a `.env` file in the repository root. Set `MONGODB_URI` and configure
the provider you intend to use:

```dotenv
MONGODB_URI=mongodb://localhost:27017
AUTH_TOKEN_SECRET=replace-with-a-random-secret-at-least-32-bytes-long
GOOGLE_CLIENT_ID=your-google-oauth-client-id
AI_PROVIDER=gemini
GEMINI_API_KEY=your-gemini-api-key
GEMINI_MODEL=your-supported-vision-model
```

For OpenAI, set `AI_PROVIDER=openai` and configure `OPENAI_API_KEY` and
`OPENAI_MODEL` instead. Keep real credentials in `.env`; do not commit them.
Generate `AUTH_TOKEN_SECRET` with:

```powershell
python -c "import secrets; print(secrets.token_urlsafe(48))"
```

## Run the application

Start the backend in one terminal:

```powershell
.\.venv\Scripts\Activate.ps1
fastapi dev app\main.py
```

Start the Streamlit UI in a second terminal:

```powershell
.\.venv\Scripts\Activate.ps1
python -m streamlit run streamlit_ui\app.py
```

Open the UI at <http://localhost:8501>. The API runs at
<http://127.0.0.1:8000>, and its interactive documentation is available at
<http://127.0.0.1:8000/docs>. By default, the UI connects to the local API; set
`CROP_API_URL` before starting Streamlit or change the server URL in the
sidebar to use a different backend.

## Account signup and login

The Streamlit UI supports username, email, and password signup, plus email and
password login alongside Google OpenID Connect. Usernames and emails are
normalized to lowercase and must each be unique. Passwords must be at least 12
characters and are stored as salted PBKDF2 hashes. Local access tokens expire
after one hour. Set `AUTH_TOKEN_SECRET` in `.env` to a cryptographically random
value of at least 32 bytes for local accounts.

Google signup/login remains optional. A first-time Google sign-in creates the
user record automatically. To enable it, configure the OAuth client in the
project's ignored `.streamlit/secrets.toml`:

```toml
[auth]
redirect_uri = "http://localhost:8501/oauth2callback"
cookie_secret = "a-long-random-secret"
expose_tokens = ["id"]
client_id = "your-google-oauth-client-id"
client_secret = "your-google-oauth-client-secret"
server_metadata_url = "https://accounts.google.com/.well-known/openid-configuration"
```

Add the same client ID as `GOOGLE_CLIENT_ID` in `.env` so the FastAPI backend
can validate the ID tokens sent by the Streamlit server. In Google Cloud
Console, add the app's callback URL as an authorized redirect URI. Use the
deployed HTTPS callback URL in production, and set it in both Google Cloud
Console and `secrets.toml`. Never commit either credentials file.
Google and password accounts using the same email are not automatically
linked; sign in using the method used when the account was created.

The backend initializes the MongoDB indexes at startup. Make sure MongoDB and
the selected AI provider are reachable before analyzing images. If the users
collection already has duplicate normalized usernames or emails, resolve them
before starting the backend so the unique indexes can be created. The email
index is partial to remain compatible with older user records that do not yet
contain an email field.

## API endpoints

| Method | Endpoint | Purpose |
| --- | --- | --- |
| `POST` | `/auth/signup` | Create an account with username, email, and password. |
| `POST` | `/auth/login` | Sign in with email/password and receive a bearer token. |
| `POST` | `/analyse/` | Analyze one uploaded image (`file` form field). |
| `POST` | `/analyse/batch` | Analyze multiple uploaded images (`files` form field). |
| `GET` | `/analyse/analyses` | List saved analysis history. |
| `GET` | `/analyse/analyses/{analysis_id}` | Retrieve an analysis by ID. |

## Storage

MongoDB stores image metadata in the `images` collection and assessments in
the `analysis` collection in the `netra_vision_db` database. Uploaded image
files are saved in the local `uploads/` directory. Local and Google accounts
are stored in the `users` collection, and each analysis is associated with its
authenticated user ID. Local account passwords are stored as salted PBKDF2
hashes, never as plaintext.

The analysis API verifies Google ID tokens or signed local bearer tokens and
limits history queries to the authenticated user's records. Serve the API over
HTTPS when it is reachable outside the local machine.

## Run tests

```powershell
python -m unittest discover -s app\tests -p "test_*.py" -v
python -m unittest discover -s streamlit_ui -p "test_*.py" -v
```
