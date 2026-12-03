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
AI_PROVIDER=gemini
GEMINI_API_KEY=your-gemini-api-key
GEMINI_MODEL=your-supported-vision-model
```

For OpenAI, set `AI_PROVIDER=openai` and configure `OPENAI_API_KEY` and
`OPENAI_MODEL` instead. Keep real credentials in `.env`; do not commit them.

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

The backend initializes the MongoDB indexes at startup. Make sure MongoDB and
the selected AI provider are reachable before analyzing images.

## API endpoints

| Method | Endpoint | Purpose |
| --- | --- | --- |
| `POST` | `/analyse/` | Analyze one uploaded image (`file` form field). |
| `POST` | `/analyse/batch` | Analyze multiple uploaded images (`files` form field). |
| `GET` | `/analyse/analyses` | List saved analysis history. |
| `GET` | `/analyse/analyses/{analysis_id}` | Retrieve an analysis by ID. |

## Storage

MongoDB stores image metadata in the `images` collection and assessments in
the `analysis` collection in the `netra_vision_db` database. Uploaded image
files are saved in the local `uploads/` directory.

The current history endpoint returns all saved analyses and does not provide
user authentication or per-user access control. Add authentication and
authorization before exposing the API to untrusted users.

## Run UI tests

```powershell
python -m unittest discover -s streamlit_ui -p "test_*.py" -v
```
