"""
Paragon + Box integration — FastAPI entry point.

Start:
    uvicorn main:app --reload

Docs:
    http://localhost:8000/docs
"""

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.openapi.utils import get_openapi
from fastapi.responses import HTMLResponse
from pydantic import BaseModel

from auth import create_paragon_token
from routes.box import router as box_router

app = FastAPI(
    title="Paragon Box Integration",
    description=(
        "FastAPI backend for Box via Paragon. "
        "Click **Authorize** and paste your Paragon user token (from `POST /auth/token`) "
        "to authenticate all Box endpoints."
    ),
    version="1.0.0",
)


def custom_openapi():
    if app.openapi_schema:
        return app.openapi_schema
    schema = get_openapi(
        title=app.title,
        version=app.version,
        description=app.description,
        routes=app.routes,
    )
    schema.setdefault("components", {})
    schema["components"]["securitySchemes"] = {
        "BearerAuth": {
            "type": "http",
            "scheme": "bearer",
            "bearerFormat": "JWT",
            "description": "Paragon user token — get one from POST /auth/token",
        }
    }
    for path in schema.get("paths", {}).values():
        for operation in path.values():
            operation.setdefault("security", [{"BearerAuth": []}])
    app.openapi_schema = schema
    return schema


app.openapi = custom_openapi

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # tighten in production
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(box_router)


# ---------------------------------------------------------------------------
# Auth — issue a Paragon user token for a given user ID
# ---------------------------------------------------------------------------

class TokenRequest(BaseModel):
    user_id: str


class TokenResponse(BaseModel):
    token: str
    project_id: str


@app.post(
    "/auth/token",
    response_model=TokenResponse,
    summary="Generate a Paragon user token",
    tags=["auth"],
)
def issue_token(body: TokenRequest):
    """
    Server-side endpoint that signs a Paragon JWT for *user_id*.

    The returned token is used:
    - As the `Authorization: Bearer <token>` header on all /box/* endpoints.
    - Client-side: passed to `paragon.authenticate(projectId, token)`.

    In production, protect this endpoint — only issue tokens to authenticated users.
    """
    if not body.user_id:
        raise HTTPException(status_code=400, detail="user_id is required")

    from config import settings

    token = create_paragon_token(body.user_id)
    return TokenResponse(token=token, project_id=settings.paragon_project_id)


@app.get("/connect", response_class=HTMLResponse, tags=["auth"], summary="Connect Box via Paragon OAuth")
def connect_portal(user_id: str = Query(..., description="Your application user ID")):
    """
    Open this URL in a browser to connect Box for a given user.
    Example: http://localhost:8000/connect?user_id=user_3
    """
    from config import settings
    token = create_paragon_token(user_id)
    return f"""<!DOCTYPE html>
<html>
<head><title>Connect Box</title></head>
<body>
  <h2>Connecting Box for user: {user_id}</h2>
  <p id="status">Loading Paragon SDK...</p>
  <pre id="debug" style="background:#f4f4f4;padding:10px;font-size:12px"></pre>
  <script src="https://cdn.useparagon.com/latest/sdk/index.js"></script>
  <script>
    (async () => {{
      const status = document.getElementById('status');
      try {{
        await paragon.authenticate("{settings.paragon_project_id}", "{token}");
        status.textContent = 'Authenticated.';

        const user = paragon.getUser();
        const integrations = paragon.getIntegrationMetadata();
        document.getElementById('debug').textContent =
          'Available integrations: ' + JSON.stringify(integrations.map(i => i.type)) + '\\n\\n' +
          'User integrations: ' + JSON.stringify(user.integrations, null, 2);

        const boxMeta = integrations.find(i => i.type === 'box');
        if (!boxMeta) {{
          status.textContent = 'Box integration is NOT enabled in your Paragon project. Go to Paragon Dashboard → Integrations → Box → Enable it first.';
          return;
        }}

        status.textContent = 'Box found. Opening OAuth flow...';
        paragon.connect("box", {{
          onSuccess: () => {{ status.textContent = 'Box connected successfully! You can close this tab.'; }},
          onError: (err) => {{ status.textContent = 'Connect error: ' + JSON.stringify(err); }}
        }});
      }} catch (e) {{
        status.textContent = 'Error: ' + e.message;
      }}
    }})();
  </script>
</body>
</html>"""


@app.get("/health", tags=["meta"])
def health():
    return {"status": "ok"}
