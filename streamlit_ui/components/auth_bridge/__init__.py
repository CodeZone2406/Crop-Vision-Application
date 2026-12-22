from pathlib import Path

import streamlit.components.v1 as components


_FRONTEND_DIR = Path(__file__).parent / "frontend" / "dist"

_auth_bridge = components.declare_component(
    "crop_vision_auth_bridge",
    path=str(_FRONTEND_DIR),
)


def auth_bridge(
    action: str,
    api_url: str,
    request_id: str,
    payload: dict | None = None,
):
    """
    Communicate with the FastAPI authentication endpoints
    through the user's browser.
    """
    return _auth_bridge(
        action=action,
        api_url=api_url,
        request_id=request_id,
        payload=payload or {},
        key="crop_vision_auth_bridge",
        default=None,
    )
