# Paragon + Box Integration (FastAPI)

FastAPI backend that integrates Box via Paragon — handles auth, OAuth connect flow, and exposes Box operations as REST endpoints.

---

## Prerequisites

- Python 3.9+
- A [Paragon](https://useparagon.com) account with a project created
- A [Box Developer](https://app.box.com/developers/console) app with OAuth 2.0

---

## Setup

### 1. Box Developer Console

1. Go to [app.box.com/developers/console](https://app.box.com/developers/console)
2. Create a new app → **Custom App** → **User Authentication (OAuth 2.0)**
3. Under **Configuration** → **OAuth 2.0 Redirect URIs**, add:
   ```
   https://passport.useparagon.com/oauth
   ```
4. Copy your **Client ID** and **Client Secret**

### 2. Paragon Dashboard

1. Go to [dashboard.useparagon.com](https://dashboard.useparagon.com) → your project
2. **Integrations** → search **Box** → Enable it
3. Paste the Box **Client ID** and **Client Secret**
4. Go to **Settings** → **Signing Keys** → copy your RSA private key

### 3. Configure `.env`

```bash
cp .env.example .env
```

Edit `.env`:

```env
PARAGON_PROJECT_ID=your_project_id
PARAGON_SIGNING_KEY="-----BEGIN PRIVATE KEY-----
<your RSA private key from Paragon dashboard>
-----END PRIVATE KEY-----"
```

### 4. Install dependencies and start

```bash
pip install -r requirements.txt
uvicorn main:app --reload
```

Swagger UI: [http://localhost:8000/docs](http://localhost:8000/docs)

---

## Usage

### Step 1 — Generate a Paragon user token

```bash
curl -X POST http://localhost:8000/auth/token \
  -H "Content-Type: application/json" \
  -d '{"user_id": "user_1"}'
```

Copy the `token` from the response.

### Step 2 — Connect Box for the user (one-time)

Open in a browser (replace `user_1` with your user ID):

```
http://localhost:8000/connect?user_id=user_1
```

This opens the Box OAuth popup. Sign in and authorize. Only needs to be done once per user.

### Step 3 — Call Box endpoints

Use `Authorization: Bearer <token>` on all `/box/*` requests.

```bash
# Create a folder
curl -X POST http://localhost:8000/box/folders \
  -H "Authorization: Bearer <token>" \
  -H "Content-Type: application/json" \
  -d '{"folder_name": "My Folder", "parent_folder_id": "0"}'

# List root folder contents
curl http://localhost:8000/box/folders/0/items \
  -H "Authorization: Bearer <token>"

# Get file metadata
curl http://localhost:8000/box/files/<file_id> \
  -H "Authorization: Bearer <token>"

# Download a file
curl http://localhost:8000/box/files/<file_id>/download \
  -H "Authorization: Bearer <token>" --output file.bin

# Search
curl "http://localhost:8000/box/search?q=report" \
  -H "Authorization: Bearer <token>"

# Upload a file from a URL
curl -X POST http://localhost:8000/box/files/upload \
  -H "Authorization: Bearer <token>" \
  -H "Content-Type: application/json" \
  -d '{"file_url": "https://example.com/doc.pdf", "file_name": "doc.pdf", "parent_folder_id": "0"}'

# Raw Box API pass-through
curl http://localhost:8000/box/proxy/folders/0 \
  -H "Authorization: Bearer <token>"
```

---

## Endpoints

| Method | Path | Description |
|--------|------|-------------|
| `POST` | `/auth/token` | Generate a Paragon user token |
| `GET` | `/connect` | Browser page to connect Box via OAuth |
| `GET` | `/box/files/{id}` | Get file metadata |
| `GET` | `/box/files/{id}/download` | Download file content |
| `DELETE` | `/box/files/{id}` | Delete a file |
| `GET` | `/box/folders/{id}` | Get folder metadata |
| `GET` | `/box/folders/{id}/items` | List folder contents |
| `POST` | `/box/folders` | Create a folder |
| `PUT` | `/box/folders/{id}/move` | Move a folder |
| `DELETE` | `/box/folders/{id}` | Delete a folder |
| `GET` | `/box/search` | Search Box content |
| `POST` | `/box/files/upload` | Upload file from URL |
| `POST` | `/box/actions` | Run any named ActionKit action |
| `GET` | `/box/actions` | List available Box actions |
| `*` | `/box/proxy/{path}` | Pass-through to any Box REST endpoint |

---

## Multi-account support

If a user connects multiple Box accounts, pass the credential ID to target a specific one:

```bash
curl http://localhost:8000/box/folders/0/items \
  -H "Authorization: Bearer <token>" \
  -H "X-Paragon-Credential: <credential_id>"
```

Credential IDs are returned by `paragon.getUser().integrations.box.allCredentials[n].id` in the JS SDK.

---

## Notes

- Paragon user tokens expire after **1 hour** — call `POST /auth/token` to get a fresh one
- The root Box folder ID is always `"0"`
- The `/box/proxy/{path}` endpoint accepts any HTTP verb and maps directly to the Box REST API
