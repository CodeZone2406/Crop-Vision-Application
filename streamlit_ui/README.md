# Netra Vision Streamlit UI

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
