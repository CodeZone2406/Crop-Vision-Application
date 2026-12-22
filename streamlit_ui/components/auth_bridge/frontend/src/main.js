import { Streamlit } from "streamlit-component-lib";

let lastRequestId = null;

async function performRequest(args) {
  const { action, api_url, request_id, payload = {} } = args;

  if (!action || !api_url || !request_id) {
    return;
  }

  // Prevent the same request from executing repeatedly
  // when Streamlit reruns the component.
  if (lastRequestId === request_id) {
    return;
  }

  lastRequestId = request_id;

  let endpoint;
  let method = "POST";
  let body;

  if (action === "login" || action === "signup") {
    endpoint = `${api_url}/auth/${action}`;
    body = JSON.stringify(payload);
  } else if (action === "refresh") {
    endpoint = `${api_url}/auth/refresh`;
  } else if (action === "logout") {
    endpoint = `${api_url}/auth/logout`;
  } else {
    Streamlit.setComponentValue({
      request_id,
      ok: false,
      error: "Unsupported authentication action.",
    });
    return;
  }

  try {
    const response = await fetch(endpoint, {
      method,
      credentials: "include",
      headers: body
        ? {
            "Content-Type": "application/json",
          }
        : {},
      ...(body ? { body } : {}),
    });

    let data = {};

    try {
      data = await response.json();
    } catch {
      data = {};
    }

    if (!response.ok) {
      Streamlit.setComponentValue({
        request_id,
        ok: false,
        status_code: response.status,
        error: data.detail || "Authentication request failed.",
      });
      return;
    }

    if (action === "logout") {
      Streamlit.setComponentValue({
        request_id,
        ok: true,
        action,
      });
      return;
    }

    const { access_token, expires_in, username } = data;

    if (
      typeof access_token !== "string" ||
      !access_token ||
      typeof expires_in !== "number" ||
      !Number.isFinite(expires_in) ||
      expires_in <= 0 ||
      typeof username !== "string" ||
      !username
    ) {
      Streamlit.setComponentValue({
        request_id,
        ok: false,
        error: "The authentication server returned an invalid response.",
      });
      return;
    }

    Streamlit.setComponentValue({
      request_id,
      ok: true,
      action,
      access_token,
      expires_in,
      username,
    });
  } catch (error) {
    Streamlit.setComponentValue({
      request_id,
      ok: false,
      error: "Unable to connect to the authentication server.",
    });
  }
}

function onRender(event) {
  const { args } = event.detail;

  performRequest(args);
  Streamlit.setFrameHeight(0);
}

Streamlit.events.addEventListener(Streamlit.RENDER_EVENT, onRender);

Streamlit.setComponentReady();
