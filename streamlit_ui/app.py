import os
import re
import time
import uuid
from typing import Any
from urllib.parse import quote

import requests
import streamlit as st
from components.auth_bridge import auth_bridge

DEFAULT_API_URL = os.getenv("CROP_API_URL", "http://localhost:8000").rstrip("/")
REQUEST_TIMEOUT = 180


PROVIDER_MAP = {
    "Gemini 3.8 Flash": "gemini",
    "GPT-6 Luna (OpenAI)": "openai",
}


class AuthenticationError(Exception):
    title = "Authentication failed"
    user_message = "Could not complete authentication. Please try again."


class InvalidCredentialsError(AuthenticationError):
    user_message = "Invalid email or password. Check your details and try again."


class AccountConflictError(AuthenticationError):
    title = "Account already exists"
    user_message = "That username or email is already in use. Try logging in instead."


class AuthenticationInputError(AuthenticationError):
    title = "Try Again"

    def __init__(self, path: str) -> None:
        if path == "signup":
            self.user_message = (
                "Enter a valid email and username. Your username must be 1-64 "
                "characters, and your password must be 12-128 characters."
            )
        else:
            self.user_message = "Enter a valid email address and password."
        super().__init__(self.user_message)


class AuthenticationServiceError(AuthenticationError):
    title = "Service unavailable"
    user_message = (
        "The authentication service is temporarily unavailable. Please try again."
    )


class AuthenticationTimeoutError(AuthenticationError):
    title = "Request timed out"
    user_message = "The authentication request timed out. Please try again."


class AuthenticationConnectionError(AuthenticationError):
    title = "Connection problem"
    user_message = "Could not connect to the authentication service. Please try again."


class AuthenticationResponseError(AuthenticationError):
    title = "Unexpected response"
    user_message = (
        "The authentication service returned an invalid response. Please try again."
    )


st.set_page_config(
    page_title="Crop Vision",
    page_icon="🌿",
    layout="wide",
    initial_sidebar_state="expanded",
)

st.markdown(
    """
    <style>
    .stApp { background: #0b1110; color: #e8f1eb; }
    [data-testid="stHeader"] { background: #0b1110; }
    [data-testid="stSidebar"] {
        background: #101a16;
        border-right: 1px solid #26382d;
    }
    .hero {
        padding: 1.5rem 1.8rem;
        margin-bottom: 1.2rem;
        border: 1px solid #304537;
        border-radius: 18px;
        background: linear-gradient(120deg, #17251c 0%, #111c17 100%);
    }
    .hero-label {
        color: #9bd6a7;
        font-size: .78rem;
        font-weight: 700;
        letter-spacing: .12em;
        text-transform: uppercase;
    }
    .hero h1 { margin: .35rem 0; color: #f0f7f1; }
    .hero p { margin: 0; color: #bdcbbf; }
    [data-testid="stFileUploader"] {
        border: 1px dashed #476451;
        border-radius: 14px;
        background: #111b17;
    }
    [data-testid="stFileUploader"] label {
        padding-left: .5rem;
    }
    [data-testid="stMetric"] {
        padding: .8rem 1rem;
        border: 1px solid #304537;
        border-radius: 12px;
        background: #111b17;
    }
    [data-testid="stExpander"] {
        border-color: #304537;
        border-radius: 12px;
        background: #111b17;
    }
    [data-testid="stTextInput"] input {
        color: #f0f7f1;
        background: #17231d;
    }
    [data-testid="stCaptionContainer"] { color: #b2c1b6; }
    </style>
    """,
    unsafe_allow_html=True,
)


def api_url(path: str) -> str:
    return f"{st.session_state.api_base_url.rstrip('/')}{path}"


def auth_headers() -> dict[str, str]:
    local_token = st.session_state.get("local_access_token")
    if isinstance(local_token, str) and local_token:
        return {"Authorization": f"Bearer {local_token}"}

    try:
        token = st.user.tokens["id"]
    except KeyError as error:
        raise RuntimeError(
            'Google ID token is unavailable. Add expose_tokens = ["id"] '
            "to the [auth] section in .streamlit/secrets.toml."
        ) from error

    if not isinstance(token, str) or not token:
        raise RuntimeError("Google returned an empty identity token.")

    return {"Authorization": f"Bearer {token}"}


def submit_local_auth(
    path: str,
    email: str,
    password: str,
    username: str | None = None,
) -> None:
    credentials = {"email": email, "password": password}
    if username is not None:
        credentials["username"] = username

    st.session_state.auth_bridge_pending = {
        "action": path,
        "payload": credentials,
        "request_id": uuid.uuid4().hex,
    }
    st.rerun()


def process_auth_bridge() -> None:
    pending = st.session_state.get("auth_bridge_pending")
    if not isinstance(pending, dict):
        return

    action = pending.get("action")
    request_id = pending.get("request_id")
    if not isinstance(action, str) or not isinstance(request_id, str):
        st.session_state.pop("auth_bridge_pending", None)
        raise RuntimeError("The pending authentication request is invalid.")  # noqa: TRY004

    result = auth_bridge(
        action=action,
        api_url=st.session_state.api_base_url,
        request_id=request_id,
        payload=pending.get("payload"),
    )
    if not isinstance(result, dict) or result.get("request_id") != request_id:
        message = (
            "Restoring your session..."
            if action == "refresh"
            else "Contacting authentication service..."
        )
        st.info(message)
        st.stop()

    st.session_state.pop("auth_bridge_pending", None)

    if not result.get("ok"):
        status_code = result.get("status_code")
        if action == "refresh" and status_code == 401:
            return
        if status_code == 401:
            error = InvalidCredentialsError()
        elif status_code == 409:
            error = AccountConflictError()
        elif status_code == 422:
            error = AuthenticationInputError(action)
        elif status_code == 429 or (
            isinstance(status_code, int) and status_code >= 500
        ):
            error = AuthenticationServiceError()
        elif result.get("error") == "Unable to connect to the authentication server.":
            error = AuthenticationConnectionError()
        else:
            error = AuthenticationError()
        st.session_state.auth_bridge_error = (
            error.title,
            error.user_message,
        )
        return

    if action == "logout":
        for key in (
            "local_access_token",
            "local_auth_expires_at",
            "local_auth_username",
        ):
            st.session_state.pop(key, None)
        st.session_state.auth_restore_attempted = True
        st.rerun()

    access_token = result.get("access_token")
    expires_in = result.get("expires_in")
    username = result.get("username")
    if (
        not isinstance(access_token, str)
        or not access_token
        or isinstance(expires_in, bool)
        or not isinstance(expires_in, (int, float))
        or expires_in <= 0
        or not isinstance(username, str)
        or not username
    ):
        error = AuthenticationResponseError()
        st.session_state.auth_bridge_error = (
            error.title,
            error.user_message,
        )
        return

    st.session_state.local_access_token = access_token
    st.session_state.local_auth_expires_at = time.time() + expires_in
    st.session_state.local_auth_username = username
    st.rerun()


def render_auth_page(google_auth_available: bool) -> None:
    login_column = st.columns([1, 1.2, 1])[1]
    with login_column, st.container(border=True):
        st.markdown(":material/eco: Crop Vision")
        st.title("Welcome")
        auth_mode = st.segmented_control(
            "Account",
            ["Log in", "Sign up"],
            default="Log in",
            key="auth-mode",
        )

        if auth_mode == "Sign up":
            with st.form("signup-form"):
                username = st.text_input("Username", key="signup-username")
                email = st.text_input("Email address", key="signup-email")
                password = st.text_input(
                    "Password",
                    type="password",
                    key="signup-password",
                )
                confirmation = st.text_input(
                    "Confirm password",
                    type="password",
                    key="signup-password-confirmation",
                )
                submitted = st.form_submit_button(
                    "Create account",
                    type="primary",
                    width="stretch",
                )
            if submitted:
                if password != confirmation:
                    st.error("The passwords do not match.")
                else:
                    submit_local_auth(
                        "signup",
                        email,
                        password,
                        username,
                    )
        else:
            with st.form("login-form"):
                email = st.text_input("Email address", key="login-email")
                password = st.text_input(
                    "Password",
                    type="password",
                    key="login-password",
                )
                submitted = st.form_submit_button(
                    "Log in",
                    type="primary",
                    width="stretch",
                )
            if submitted:
                submit_local_auth("login", email, password)

        if google_auth_available:
            st.divider()
            if st.button(
                "Sign up or log in with Google",
                icon=":material/login:",
                width="stretch",
            ):
                st.login()
            st.caption(
                "New Google users are signed up automatically; existing "
                "users are logged in."
            )
        else:
            st.divider()
            st.button(
                "Sign up or log in with Google",
                icon=":material/login:",
                width="stretch",
                disabled=True,
            )
            st.warning(
                "Google sign-in is not configured for this Streamlit "
                "process. Start the app from the repository root and "
                "configure `[auth]` in `.streamlit/secrets.toml`."
            )


def get_history(
    base_url: str,
    headers: dict[str, str],
) -> list[dict[str, Any]]:
    response = requests.get(
        f"{base_url.rstrip('/')}/analyse/analyses",
        headers=headers,
        timeout=REQUEST_TIMEOUT,
    )
    response.raise_for_status()
    data = response.json()
    if not isinstance(data, dict):
        raise TypeError("The API returned an unexpected history format.")
    analyses = data.get("analyses", [])
    if not isinstance(analyses, list):
        raise TypeError("The API returned an unexpected history format.")
    return [item for item in analyses if isinstance(item, dict)]


def delete_analysis(
    base_url: str,
    headers: dict[str, str],
    analysis_id: str,
) -> None:
    response = requests.delete(
        f"{base_url.rstrip('/')}/analyse/delete-analysis/{quote(analysis_id, safe='')}",
        headers=headers,
        timeout=REQUEST_TIMEOUT,
    )
    response.raise_for_status()


def get_analysis_image(
    base_url: str,
    headers: dict[str, str],
    image_id: str,
) -> bytes:
    response = requests.get(
        f"{base_url.rstrip('/')}/analyse/images/{image_id}",
        headers=headers,
        timeout=REQUEST_TIMEOUT,
    )
    response.raise_for_status()
    if not response.content:
        raise ValueError("The image service returned an empty image.")
    return response.content


@st.dialog(title="Analysis Image", width="medium", position="center", dismissible=True)
def show_analysis_image(image_data: bytes, alt_text: str) -> None:
    st.image(image_data, width="stretch", alt=alt_text)


def select_analysis(analysis_id: str) -> None:
    st.session_state.selected_analysis_id = analysis_id


def request_analysis_deletion(analysis_id: str) -> None:
    st.session_state.pending_analysis_delete = analysis_id


@st.dialog("Delete analysis?", width="small")
def confirm_analysis_deletion(analysis_id: str) -> None:
    st.write("Delete this analysis and its uploaded image? This cannot be undone.")
    confirm_column, cancel_column = st.columns(2)
    if confirm_column.button(
        "Delete",
        icon=":material/delete:",
        type="primary",
        width="stretch",
        key="confirm-analysis-delete",
    ):
        try:
            delete_analysis(
                st.session_state.api_base_url,
                API_HEADERS,
                analysis_id,
            )
        except requests.exceptions.HTTPError as error:
            detail = error.response.text if error.response is not None else str(error)
            st.error(f"Could not delete analysis: {detail}")
        except requests.exceptions.RequestException as error:
            st.error(f"Could not connect to delete the analysis: {error}")
        else:
            st.session_state.analysis_history = None
            st.session_state.history_error = None
            if st.session_state.selected_analysis_id == analysis_id:
                st.session_state.selected_analysis_id = None
            st.session_state.pending_analysis_delete = None
            st.rerun()

    if cancel_column.button(
        "Cancel",
        width="stretch",
        key="cancel-analysis-delete",
    ):
        st.session_state.pending_analysis_delete = None
        st.rerun()


def readable_date(value: Any) -> str:
    if not value:
        return "Date unavailable"
    return str(value).replace("T", " ").split(" ", 1)[0]


def format_instructions(value: Any) -> str:
    if not isinstance(value, str) or not value.strip():
        return "No instructions were provided."

    instructions = value.strip()
    steps = re.split(r"\s+(?=\d+\.\s)", instructions)
    if len(steps) > 1:
        return "\n".join(step.strip() for step in steps)

    lines = [line.strip() for line in instructions.splitlines() if line.strip()]
    if len(lines) > 1:
        return "\n".join(
            line if re.match(r"^\d+\.\s", line) else f"{index}. {line}"
            for index, line in enumerate(lines, start=1)
        )

    return instructions


def render_analysis(analysis: dict[str, Any], key_prefix: str) -> None:
    crop = analysis.get("crop_detected") or "Plant not identified"
    severity = str(analysis.get("severity") or "unknown").capitalize()
    overall_health = analysis.get("overall_health") or "No health summary was provided."

    left, middle, right = st.columns(3)
    left.metric("Plant detected", crop)
    middle.metric("Assessment", severity)
    right.metric("Analyzed", readable_date(analysis.get("analysis_date")))

    st.markdown("#### What this means")
    st.write(overall_health)

    diseases = analysis.get("diseases")
    st.markdown("#### Findings")
    if isinstance(diseases, list) and diseases:
        for disease in diseases:
            if not isinstance(disease, dict):
                continue
            name = disease.get("name") or "Unidentified finding"
            confidence = disease.get("confidence")
            label = name
            if isinstance(confidence, (int, float)):
                label += f" · {confidence:.0%} confidence"
            with st.container(border=True):
                st.write(label)
                st.write(disease.get("description") or "No additional description.")
    else:
        st.info("No diseases were reported for this image.")

    treatments = analysis.get("treatments")
    st.markdown("#### Recommended next steps")
    if isinstance(treatments, list) and treatments:
        for index, treatment in enumerate(treatments, start=1):
            if not isinstance(treatment, dict):
                continue
            title = treatment.get("treatment_name") or f"Recommendation {index}"
            treatment_type = treatment.get("treatment_type")
            urgency = treatment.get("urgency")
            details = " · ".join(
                str(value) for value in (treatment_type, urgency) if value
            )
            with st.expander(
                f"{index}. {title}" + (f" — {details}" if details else "")
            ):
                st.markdown(format_instructions(treatment.get("instructions")))
    else:
        st.info("No treatment recommendations were provided.")

    notes = analysis.get("additional_notes")
    if notes:
        st.markdown("#### Additional notes")
        st.write(notes)


if "api_base_url" not in st.session_state:
    st.session_state.api_base_url = DEFAULT_API_URL

google_auth_available = hasattr(st.user, "is_logged_in")
google_login_status = bool(getattr(st.user, "is_logged_in", False))
if google_login_status:
    expires_at = st.user.get("exp", 0)
    if not isinstance(expires_at, (int, float)) or expires_at <= time.time():
        st.logout()
        st.stop()

local_token = st.session_state.get("local_access_token")
local_expires_at = st.session_state.get("local_auth_expires_at", 0)
if local_token and (
    not isinstance(local_expires_at, (int, float)) or local_expires_at <= time.time()
):
    for key in (
        "local_access_token",
        "local_auth_expires_at",
        "local_auth_username",
    ):
        st.session_state.pop(key, None)
    local_token = None
    st.session_state.auth_restore_attempted = False

process_auth_bridge()
local_token = st.session_state.get("local_access_token")

if (
    not google_login_status
    and not local_token
    and not st.session_state.get("auth_restore_attempted", False)
):
    st.session_state.auth_restore_attempted = True
    st.session_state.auth_bridge_pending = {
        "action": "refresh",
        "payload": {},
        "request_id": uuid.uuid4().hex,
    }
    st.rerun()

auth_bridge_error = st.session_state.pop("auth_bridge_error", None)
if isinstance(auth_bridge_error, tuple) and len(auth_bridge_error) == 2:
    st.error(auth_bridge_error[1], title=auth_bridge_error[0])

if not google_login_status and not local_token:
    render_auth_page(google_auth_available)
    st.stop()

try:
    API_HEADERS = auth_headers()
except RuntimeError as error:
    st.error(str(error), title="Google sign-in configuration")
    st.stop()


if "last_results" not in st.session_state:
    st.session_state.last_results = None
if "selected_analysis_id" not in st.session_state:
    st.session_state.selected_analysis_id = None
if "analysis_history" not in st.session_state:
    st.session_state.analysis_history = None
if "history_api_url" not in st.session_state:
    st.session_state.history_api_url = st.session_state.api_base_url.rstrip("/")
if "history_error" not in st.session_state:
    st.session_state.history_error = None
if "pending_analysis_delete" not in st.session_state:
    st.session_state.pending_analysis_delete = None
if "upload_widget_version" not in st.session_state:
    st.session_state.upload_widget_version = 0


username = (
    st.session_state.get("local_auth_username")
    if local_token
    else st.user.get("email", "Google user")
)

with st.sidebar:
    st.markdown("## 🌱 Crop Vision")
    st.caption("Crop health analysis, made easier to understand.")
    if st.button("Log out", icon=":material/logout:", width="stretch"):
        if local_token:
            st.session_state.auth_bridge_pending = {
                "action": "logout",
                "payload": {},
                "request_id": uuid.uuid4().hex,
            }
            st.rerun()
        else:
            st.logout()
            st.stop()

    current_api_url = st.session_state.api_base_url.rstrip("/")
    if st.session_state.history_api_url != current_api_url:
        st.session_state.history_api_url = current_api_url
        st.session_state.analysis_history = None
        st.session_state.history_error = None

    if st.button("＋ New analysis", width="stretch"):
        st.session_state.selected_analysis_id = None
        st.session_state.last_results = None
        st.session_state.pop("analysis_completed", None)
        st.session_state.upload_widget_version += 1

    st.divider()
    st.markdown("### Analysis history")
    if st.button("Refresh history", key="refresh-history", width="stretch"):
        st.session_state.analysis_history = None
        st.session_state.history_error = None
    try:
        if (
            st.session_state.analysis_history is None
            and not st.session_state.history_error
        ):
            st.session_state.analysis_history = get_history(
                current_api_url,
                API_HEADERS,
            )
        analyses = list(st.session_state.analysis_history or [])
        analyses.sort(
            key=lambda item: str(item.get("analysis_date") or ""),
            reverse=True,
        )
    except requests.exceptions.HTTPError as error:
        detail = error.response.text if error.response is not None else str(error)
        st.session_state.history_error = f"Could not load history: {detail}"
        analyses = []
    except ValueError as error:
        st.session_state.history_error = f"Could not read the history response: {error}"
        analyses = []
    except requests.exceptions.RequestException as error:
        st.session_state.history_error = (
            f"Could not connect to the history service: {error}"
        )
        analyses = []

    if st.session_state.history_error:
        st.error(st.session_state.history_error)
    elif not analyses:
        st.caption("No saved analyses yet.")
    else:
        for index, analysis in enumerate(analyses):
            analysis_id = str(
                analysis.get("analysis_id") or analysis.get("id") or f"history-{index}"
            )
            title_column, delete_column = st.columns(
                [0.82, 0.18],
                vertical_alignment="center",
            )
            title_column.button(
                str(analysis.get("title") or "Untitled analysis"),
                key=f"history-link-{analysis_id}",
                type=(
                    "primary"
                    if st.session_state.selected_analysis_id == analysis_id
                    else "secondary"
                ),
                width="stretch",
                on_click=select_analysis,
                args=(analysis_id,),
            )
            delete_id = analysis.get("analysis_id")
            if delete_column.button(
                "",
                key=f"history-delete-{analysis_id}",
                icon=":material/delete:",
                help="Delete this analysis",
                type="tertiary",
                width="stretch",
                disabled=not isinstance(delete_id, str) or not delete_id,
            ):
                request_analysis_deletion(delete_id)  # pyright: ignore[reportArgumentType]

pending_analysis_delete = st.session_state.pending_analysis_delete
if isinstance(pending_analysis_delete, str) and pending_analysis_delete:
    confirm_analysis_deletion(pending_analysis_delete)

selected_analysis = next(
    (
        analysis
        for index, analysis in enumerate(analyses)
        if str(analysis.get("analysis_id") or analysis.get("id") or f"history-{index}")
        == st.session_state.selected_analysis_id
    ),
    None,
)


if selected_analysis:
    image_id = selected_analysis.get("image_id")
    if isinstance(image_id, str) and image_id:
        image_alt = (
            "Uploaded plant image for "
            f"{selected_analysis.get('title') or 'this analysis'}"
        )
        try:
            image_data = get_analysis_image(
                st.session_state.api_base_url,
                API_HEADERS,
                image_id,
            )
        except requests.exceptions.HTTPError as error:
            status_code = (
                error.response.status_code if error.response is not None else None
            )
            if status_code == 404:
                st.info("The image for this analysis is no longer available.")
            else:
                st.error(f"Could not load the analysis image (HTTP {status_code}).")
        except ValueError as error:
            st.error(f"Could not load the analysis image: {error}")
        except requests.exceptions.RequestException as error:
            st.error(f"Could not connect to the image service: {error}")
        else:
            image_column, _ = st.columns([1, 5])
            with image_column:
                st.image(image_data, width=160, alt=image_alt)
                if st.button(
                    "Enlarge image",
                    key=f"enlarge-analysis-image-{image_id}",
                    icon=":material/zoom_in:",
                ):
                    show_analysis_image(image_data, image_alt)

    st.title(selected_analysis.get("crop_detected") or "Plant analysis")
    st.caption(
        f"Saved analysis · {readable_date(selected_analysis.get('analysis_date'))}"
    )
    render_analysis(selected_analysis, "selected-history")
    st.stop()

st.markdown(
    """
    <div class="hero">
        <div class="hero-label">Crop health workspace</div>
        <h1>Understand what your plants are telling you.</h1>
        <p>Upload a photo for an AI assessment, practical recommendations, and a clear record of every analysis.</p>
    </div>
    """,
    unsafe_allow_html=True,
)

analyze_tab = st.container(horizontal_alignment="center")

with analyze_tab:
    st.subheader("Upload plant images")
    st.write("Choose one image or several to analyze them together.")
    uploaded_files = st.file_uploader(
        key=f"analysis-upload-{st.session_state.upload_widget_version}",
        label="Select JPEG or PNG images",
        type=["jpg", "jpeg", "png"],
        accept_multiple_files=True,
    )

    with st.sidebar:
        st.header("Model Configuration")
        selected_label = st.radio(
            "Select LLM",
            list(PROVIDER_MAP.keys()),
        )
        selected_provider = PROVIDER_MAP[selected_label]

    if uploaded_files:
        if len(uploaded_files) == 1:
            uploaded_file = uploaded_files[0]
            st.image(
                uploaded_file,
                caption=uploaded_file.name,
                width=320,
                alt=f"Preview of {uploaded_file.name}",
            )
            st.caption(f"{uploaded_file.size / 1024:.0f} KB")
        else:
            with st.container(
                horizontal=True,
                wrap=False,
                height=360,
                key="image-preview-gallery",
            ):
                for index, uploaded_file in enumerate(uploaded_files):
                    with st.container(width=220, key=f"image-preview-card-{index}"):
                        st.image(
                            uploaded_file,
                            width="stretch",
                            alt=f"Preview of {uploaded_file.name}",
                        )
                        st.caption(uploaded_file.name)
                        st.caption(f"{uploaded_file.size / 1024:.0f} KB")

    if st.button(
        "Analyze image" if len(uploaded_files or []) == 1 else "Analyze images",
        type="primary",
        disabled=not uploaded_files,
        width="stretch",
    ):
        endpoint = "/analyse/" if len(uploaded_files) == 1 else "/analyse/batch"
        field_name = "file" if len(uploaded_files) == 1 else "files"
        files = [
            (
                field_name,
                (item.name, item.getvalue(), item.type or "application/octet-stream"),
            )
            for item in uploaded_files
        ]
        try:
            with st.spinner(
                "Analyzing your image" + ("s" if len(files) > 1 else "") + "..."
            ):
                response = requests.post(
                    api_url(endpoint),
                    files=files,
                    data={"provider": selected_provider},
                    headers=API_HEADERS,
                    timeout=(10, REQUEST_TIMEOUT * len(files) + 30),
                )
                response.raise_for_status()
                payload = response.json()
                if not isinstance(payload, dict):
                    raise TypeError(
                        "The server returned an unexpected analysis format."
                    )
                st.session_state.last_results = payload
                st.session_state.analysis_completed = True
                st.session_state.analysis_history = None
                st.session_state.history_error = None
                st.rerun()
        except requests.exceptions.Timeout:
            st.error(
                "The analysis request timed out. The model may be busy; "
                "please try again."
            )
        except requests.exceptions.HTTPError as error:
            status_code = (
                error.response.status_code if error.response is not None else None
            )
            if status_code in (429, 503):
                st.error(
                    "The AI service is temporarily unavailable or rate-limited. "
                    "Please try again shortly."
                )
            elif status_code == 504:
                st.error(
                    "The model took too long to analyze the image. Please try again."
                )
            else:
                detail = (
                    error.response.text if error.response is not None else str(error)
                )
                st.error(f"The analysis request failed: {detail}")
        except ValueError as error:
            st.error(f"The server returned an invalid response: {error}")
        except requests.exceptions.RequestException as error:
            st.error(f"Could not connect to the analysis server: {error}")

    result_payload = st.session_state.last_results
    if result_payload:
        if st.session_state.pop("analysis_completed", False):
            st.success("Analysis complete. Your result has been saved to history.")
        st.divider()
        st.subheader("Analysis results")
        batch_results = result_payload.get("results")
        if isinstance(batch_results, list):
            st.caption(f"{len(batch_results)} image(s) analyzed")
            for index, item in enumerate(batch_results):
                if not isinstance(item, dict):
                    continue
                filename = item.get("filename") or "Image result"
                with st.container(border=True):
                    st.markdown(f"### {filename} · {index + 1}")
                    result = item.get("result")
                    if isinstance(result, dict):
                        render_analysis(result, f"latest-{index}")
                    else:
                        st.warning(
                            "This image did not include a readable analysis result."
                        )
        else:
            result = result_payload.get("result")
            if isinstance(result, dict):
                render_analysis(result, "latest-single")
            else:
                st.warning(
                    "The server response did not include a readable analysis result."
                )
