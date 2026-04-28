"""
Box routes — all Box operations go through Paragon.

Two Paragon surfaces are exposed:
  1. Proxy API  — raw Box REST API calls, forwarded transparently.
  2. ActionKit  — named high-level actions (BOX_GET_FILE_BY_ID, etc.).

Every request requires a Paragon user token passed as a Bearer token
in the Authorization header.  The helper `_paragon_headers` builds
the common header set from that token.
"""

from typing import Any, Optional

import httpx
from fastapi import APIRouter, Depends, Header, HTTPException, Request, Response
from fastapi.responses import StreamingResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel

from config import settings

_bearer = HTTPBearer(scheme_name="BearerAuth")

router = APIRouter(prefix="/box", tags=["box"])

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

PROXY_BASE = f"{settings.paragon_proxy_base}/projects/{settings.paragon_project_id}/sdk/proxy/box"
ACTIONKIT_BASE = f"{settings.paragon_actionkit_base}/projects/{settings.paragon_project_id}/actions"


def _paragon_headers(
    credentials: HTTPAuthorizationCredentials = Depends(_bearer),
    credential_id: Optional[str] = Header(None, alias="X-Paragon-Credential"),
) -> dict:
    """Build headers forwarded to every Paragon request."""
    headers = {
        "Authorization": f"Bearer {credentials.credentials}",
        "Content-Type": "application/json",
    }
    if credential_id:
        headers["X-Paragon-Credential"] = credential_id
    return headers


async def _proxy_request(
    method: str,
    path: str,
    headers: dict,
    body: Any = None,
    raw_response: bool = False,
) -> httpx.Response:
    """Forward a request to Paragon's proxy and return the raw httpx.Response."""
    url = f"{PROXY_BASE}/{path.lstrip('/')}"
    if raw_response:
        headers["X-Paragon-Use-Raw-Response"] = "1"

    async with httpx.AsyncClient(timeout=60.0) as client:
        resp = await client.request(method, url, headers=headers, json=body)

    if resp.status_code >= 400:
        raise HTTPException(status_code=resp.status_code, detail=resp.text)
    return resp


# ---------------------------------------------------------------------------
# Pydantic models
# ---------------------------------------------------------------------------

class ActionRequest(BaseModel):
    action: str
    parameters: dict[str, Any] = {}


class CreateFolderRequest(BaseModel):
    folder_name: str
    parent_folder_id: str = "0"


class UploadFileRequest(BaseModel):
    file_url: str          # publicly accessible URL Paragon will fetch
    file_name: str
    parent_folder_id: str = "0"


class MoveRequest(BaseModel):
    destination_folder_id: str


class SearchRequest(BaseModel):
    query: str


# ---------------------------------------------------------------------------
# Generic proxy pass-through
# ---------------------------------------------------------------------------

@router.api_route(
    "/proxy/{path:path}",
    methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
    summary="Pass-through proxy to Box REST API via Paragon",
)
async def proxy(
    path: str,
    request: Request,
    headers: dict = Depends(_paragon_headers),
):
    """
    Forward any Box REST API call through Paragon's proxy.

    Example — list root folder items:
        GET /box/proxy/folders/0/items

    Example — create a shared link:
        PUT /box/proxy/files/12345?fields=shared_link
        body: {"shared_link": {"access": "open"}}
    """
    body = None
    if request.method in ("POST", "PUT", "PATCH"):
        body = await request.json()

    raw = request.headers.get("X-Paragon-Use-Raw-Response") == "1"
    resp = await _proxy_request(request.method, path, headers, body=body, raw_response=raw)

    if raw:
        return StreamingResponse(
            content=resp.aiter_bytes(),
            media_type=resp.headers.get("content-type", "application/octet-stream"),
        )

    return resp.json()


# ---------------------------------------------------------------------------
# File endpoints
# ---------------------------------------------------------------------------

@router.get("/files/{file_id}", summary="Get file metadata by ID")
async def get_file(file_id: str, headers: dict = Depends(_paragon_headers)):
    resp = await _proxy_request("GET", f"files/{file_id}", headers)
    return resp.json()


@router.get("/files/{file_id}/download", summary="Download file content")
async def download_file(file_id: str, headers: dict = Depends(_paragon_headers)):
    """Returns the raw file bytes streamed back to the caller."""
    resp = await _proxy_request("GET", f"files/{file_id}/content", headers, raw_response=True)
    return StreamingResponse(
        content=resp.aiter_bytes(),
        media_type=resp.headers.get("content-type", "application/octet-stream"),
        headers={"Content-Disposition": resp.headers.get("Content-Disposition", "attachment")},
    )


@router.delete("/files/{file_id}", summary="Delete a file")
async def delete_file(file_id: str, headers: dict = Depends(_paragon_headers)):
    await _proxy_request("DELETE", f"files/{file_id}", headers)
    return {"deleted": True, "file_id": file_id}


# ---------------------------------------------------------------------------
# Folder endpoints
# ---------------------------------------------------------------------------

@router.get("/folders/{folder_id}", summary="Get folder metadata by ID")
async def get_folder(folder_id: str, headers: dict = Depends(_paragon_headers)):
    resp = await _proxy_request("GET", f"folders/{folder_id}", headers)
    return resp.json()


@router.get("/folders/{folder_id}/items", summary="List items inside a folder")
async def list_folder_items(
    folder_id: str,
    limit: int = 100,
    offset: int = 0,
    headers: dict = Depends(_paragon_headers),
):
    resp = await _proxy_request(
        "GET", f"folders/{folder_id}/items?limit={limit}&offset={offset}", headers
    )
    return resp.json()


@router.post("/folders", summary="Create a new folder")
async def create_folder(body: CreateFolderRequest, headers: dict = Depends(_paragon_headers)):
    resp = await _proxy_request(
        "POST",
        "folders",
        headers,
        body={"name": body.folder_name, "parent": {"id": body.parent_folder_id}},
    )
    return resp.json()


@router.put("/folders/{folder_id}/move", summary="Move a folder to a new parent")
async def move_folder(
    folder_id: str, body: MoveRequest, headers: dict = Depends(_paragon_headers)
):
    resp = await _proxy_request(
        "PUT",
        f"folders/{folder_id}",
        headers,
        body={"parent": {"id": body.destination_folder_id}},
    )
    return resp.json()


@router.delete("/folders/{folder_id}", summary="Delete a folder")
async def delete_folder(
    folder_id: str,
    recursive: bool = False,
    headers: dict = Depends(_paragon_headers),
):
    await _proxy_request("DELETE", f"folders/{folder_id}?recursive={str(recursive).lower()}", headers)
    return {"deleted": True, "folder_id": folder_id}


# ---------------------------------------------------------------------------
# Search
# ---------------------------------------------------------------------------

@router.get("/search", summary="Search Box content")
async def search(q: str, limit: int = 30, headers: dict = Depends(_paragon_headers)):
    resp = await _proxy_request("GET", f"search?query={q}&limit={limit}", headers)
    return resp.json()


# ---------------------------------------------------------------------------
# Upload (via ActionKit — fetches from a URL)
# ---------------------------------------------------------------------------

@router.post("/files/upload", summary="Upload a file to Box from a URL")
async def upload_file(body: UploadFileRequest, headers: dict = Depends(_paragon_headers)):
    """
    Paragon ActionKit fetches the file from *file_url* and uploads it to Box.
    The file must be publicly accessible (or a pre-signed URL).
    """
    action_payload = {
        "action": "BOX_SAVE_FILE",
        "parameters": {
            "file": body.file_url,
            "fileAttributes": {
                "name": body.file_name,
                "parent": {"id": body.parent_folder_id},
            },
        },
    }
    async with httpx.AsyncClient(timeout=60.0) as client:
        resp = await client.post(ACTIONKIT_BASE, headers=headers, json=action_payload)
    if resp.status_code >= 400:
        raise HTTPException(status_code=resp.status_code, detail=resp.text)
    return resp.json()


# ---------------------------------------------------------------------------
# ActionKit — generic named-action pass-through
# ---------------------------------------------------------------------------

@router.post("/actions", summary="Execute a named Paragon ActionKit action")
async def run_action(body: ActionRequest, headers: dict = Depends(_paragon_headers)):
    """
    Execute any Box ActionKit action by name.

    Available actions (non-exhaustive):
      BOX_GET_FILE_BY_ID, BOX_DOWNLOAD_FILE, BOX_SAVE_FILE,
      BOX_LIST_FILES, BOX_GET_FOLDER_BY_ID, BOX_SEARCH_FOLDERS,
      BOX_CREATE_FOLDER, BOX_MOVE_FOLDER, BOX_DELETE_FOLDER
    """
    async with httpx.AsyncClient(timeout=60.0) as client:
        resp = await client.post(
            ACTIONKIT_BASE,
            headers=headers,
            json={"action": body.action, "parameters": body.parameters},
        )
    if resp.status_code >= 400:
        raise HTTPException(status_code=resp.status_code, detail=resp.text)
    return resp.json()


@router.get("/actions", summary="List available Box ActionKit actions (JSON schema)")
async def list_actions(headers: dict = Depends(_paragon_headers)):
    url = f"{ACTIONKIT_BASE}?format=json_schema&integrations=box&limit_to_available=true"
    async with httpx.AsyncClient(timeout=30.0) as client:
        resp = await client.get(url, headers=headers)
    if resp.status_code >= 400:
        raise HTTPException(status_code=resp.status_code, detail=resp.text)
    return resp.json()
