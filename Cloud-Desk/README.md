# CloudDesk

[![CI](https://github.com/Njbalamani/CLOUD-DESK/actions/workflows/ci.yml/badge.svg)](https://github.com/Njbalamani/CLOUD-DESK/actions/workflows/ci.yml)

CloudDesk is a private-by-default document workspace built with Django, Django REST Framework, PostgreSQL, Celery and Redis. It combines secure file storage, workspace RBAC, controlled sharing, version history, grounded document AI, real analytics and a complete audit trail in one production-shaped application.

**Maintainer:** N J Bala Manikantan

## Contents

- [Why CloudDesk](#why-clouddesk)
- [Architecture](#architecture)
- [Core flows](#core-flows)
- [Technology stack](#technology-stack)
- [Install requirements](#install-requirements)
- [Local development](#local-development)
- [Docker deployment](#docker-deployment)
- [Verification and quality gates](#verification-and-quality-gates)
- [REST API](#rest-api)
- [Security model](#security-model)
- [Configuration](#configuration)
- [Maintenance](#maintenance)
- [Repository layout](#repository-layout)
- [Documentation](#documentation)
- [License](#license)

## Why CloudDesk

- **Private storage first** — no public media URLs; every download passes an authorization-checked view.
- **Workspace RBAC** — owner, admin, editor and viewer roles with explicit per-file grants.
- **Controlled links** — hashed tokens, optional password, expiry, usage limits, revocation and event tracking.
- **Versioning and recovery** — version history, trash, restore-as-new-version and metadata comparison.
- **Grounded AI** — extraction, summaries, topics, answers and search derived only from uploaded documents.
- **Real analytics** — storage counters are recomputed from persisted file and version records.
- **Auditable** — uploads, downloads, sharing, AI, permission and recovery actions are logged with actor, IP and user agent.
- **Premium UI** — responsive glass interface, CSS charts, accessible navigation and dependency-free JavaScript.
- **Hardened browser boundary** — no third-party CDNs, nonce-based CSP, local PWA icons and branded error pages.
- **Operable** — health check, structured JSON logs, Celery beat schedule and maintenance commands.

## Architecture

```mermaid
flowchart TB
    subgraph Client["Client layer"]
        Browser["Browser UI"]
        ApiClient["API client"]
    end

    subgraph Django["Django application"]
        Web["Web views"]
        DRF["REST API v1"]
        Auth["Session + token auth"]
        Policy["Central permission policy"]
        Services["File, sharing and AI services"]
        Analytics["Storage analytics"]
        Audit["Audit middleware + logs"]
    end

    subgraph Async["Background processing"]
        Redis["Redis broker"]
        Worker["Celery worker"]
        Beat["Celery beat"]
    end

    subgraph Data["Persistent data"]
        Postgres["PostgreSQL or SQLite"]
        Objects["Private filesystem or private S3"]
    end

    Browser --> Web
    Browser --> DRF
    ApiClient --> DRF
    DRF --> Auth
    DRF --> Policy
    Policy --> Services
    Web --> Services
    Services --> Analytics
    Services --> Audit
    Services --> Objects
    Services --> Postgres
    Beat --> Redis
    Redis --> Worker
    Worker --> Services
```

## Core flows

### Upload and AI analysis

```mermaid
flowchart TD
    A[User uploads file] --> B[Sanitize name and validate signature]
    B --> C[Write to private storage with UUID key]
    C --> D[Create file and version records]
    D --> E[Update real storage usage]
    E --> F[Write audit event]
    F --> G[Extract text locally]
    G --> H[Generate grounded summary and topics]
    H --> I[Return file metadata to UI]
```

### Controlled sharing

```mermaid
flowchart TD
    A[Owner creates link] --> B[Generate 48-byte token]
    B --> C[Store token hash only]
    C --> D[Apply expiry, password and usage limits]
    D --> E[Recipient opens public link]
    E --> F{Link valid?}
    F -- No --> G[Block access and log event]
    F -- Yes --> H[Authorize preview or download]
    H --> I[Increment counters and audit event]
```

### Private download

```mermaid
sequenceDiagram
    participant Client
    participant API as DRF view
    participant Policy as Permission policy
    participant Storage as Private storage
    participant Audit as Audit log

    Client->>API: GET /files/{id}/download/
    API->>Policy: can_view_file(user, file)
    alt authorized
        API->>Storage: read(storage_key)
        Storage-->>API: bytes
        API->>Audit: record file.downloaded
        API-->>Client: attachment response
    else unauthorized
        API-->>Client: 404 without content
    end
```

## Technology stack

| Layer | Technology |
| --- | --- |
| Backend | Python 3.12, Django 6, Django REST Framework |
| Database | PostgreSQL in Docker, SQLite for zero-setup development |
| Async | Celery, Redis, Celery beat |
| Storage | Private local filesystem or private S3-compatible bucket |
| AI/NLP | pypdf, python-docx, Pillow, deterministic retrieval and extractive summarization |
| Frontend | HTML5, CSS3, dependency-free JavaScript |
| Security | Nonce-based CSP, hardened headers, DRF throttling, central RBAC |
| Operations | GitHub Actions, Docker Compose, health check, rotating JSON logs |

## Install requirements

### Prerequisites

- Python 3.12 or newer
- Git
- Docker and Docker Compose for container deployment
- Redis and PostgreSQL only when running the full production-style stack locally

### Python dependencies

```powershell
python -m pip install --upgrade pip
pip install -r requirements.txt
pip install ruff
```

## Local development

### Windows PowerShell

```powershell
git clone https://github.com/Njbalamani/CLOUD-DESK.git
cd CLOUD-DESK\Cloud-Desk
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
pip install ruff
copy .env.example .env
python manage.py migrate
python manage.py createsuperuser
python manage.py runserver
```

### macOS / Linux

```bash
git clone https://github.com/Njbalamani/CLOUD-DESK.git
cd CLOUD-DESK/Cloud-Desk
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
pip install -r requirements.txt
pip install ruff
cp .env.example .env
python manage.py migrate
python manage.py createsuperuser
python manage.py runserver
```

Open `http://127.0.0.1:8000/`. Registration automatically creates a private workspace.

## Docker deployment

```powershell
cd Cloud-Desk
copy .env.example .env
docker compose up --build
```

The Compose stack starts PostgreSQL, Redis, the Django/gunicorn web service, a Celery worker and the Celery beat scheduler. Set a random `DJANGO_SECRET_KEY`, `DJANGO_DEBUG=false`, trusted hosts, TLS cookie settings and real database credentials before exposing the service publicly.

## Verification and quality gates

```powershell
python manage.py check
python manage.py makemigrations --check --dry-run
python manage.py test --verbosity 1
python -m compileall -q apps config
ruff check .
ruff format --check .
```

The repository CI workflow runs the same checks on pushes and pull requests.

## REST API

Base path: `/api/v1/`. The browser UI uses session auth; API clients use DRF tokens returned by registration/login.

| Area | Endpoints |
| --- | --- |
| Auth | `auth/register/`, `auth/login/`, `auth/logout/`, `auth/profile/`, `auth/password/change/`, `auth/token/rotate/`, `auth/data/export/` |
| Workspaces | `workspaces/`, `workspaces/<id>/`, `workspaces/<id>/members/` |
| Files | `files/`, `files/<id>/`, `files/<id>/download/`, `files/<id>/preview/`, `files/search/`, `files/recent/`, `files/trash/`, `files/favorites/`, `files/bulk-download/`, `files/bulk/` |
| Folders | `files/folders/`, `files/folders/<id>/` |
| Versions | `files/<id>/versions/`, `files/<id>/versions/<version_id>/restore/` |
| Comments | `files/<id>/comments/`, `files/<id>/comments/<comment_id>/` |
| Shared | `files/shared/` |
| Sharing | `sharing/links/`, `sharing/permissions/`, `sharing/events/`, `sharing/public/<token>/`, `sharing/public/<token>/preview/` |
| AI | `ai/extract/`, `ai/analyze/`, `ai/search/`, `ai/history/<id>/` |
| Analytics | `analytics/dashboard/`, `analytics/storage/` |
| Notifications | `notifications/`, `notifications/read-all/` |
| Audit | `audit/`, `audit/?export=csv` |

Health is available at `/health/` for load balancers and Docker.

Example upload with token auth:

```powershell
curl -H "Authorization: Token <your-token>" -F "file=@report.pdf" http://127.0.0.1:8000/api/v1/files/
```

## Security model

- Uploaded names are sanitized with Unicode NFKC, path stripping, control-character removal and Windows reserved-name handling.
- Storage keys are random UUID paths, and extension, size and file signature are validated before persistence.
- Access is checked centrally against workspace role and explicit file grants before every metadata, preview, download and AI operation.
- Sharing tokens are random 48-byte URL-safe values; only their SHA-256 hash is stored.
- Tokens support password protection, expiry, usage limits and revocation.
- S3 storage uses private buckets, SSE-S3 and short-lived presigned URLs where needed.
- Audit logs record actor, target, IP, user agent, severity and metadata.
- Every response includes hardening headers and a per-request CSP nonce; API requests are rate-limited.

## Configuration

| Variable | Purpose |
| --- | --- |
| `DJANGO_SECRET_KEY` | Django signing key; must be random and secret in production |
| `DJANGO_DEBUG` | Debug mode; keep `false` in production |
| `DJANGO_ALLOWED_HOSTS` | Comma-separated allowed hostnames |
| `DATABASE_URL` | PostgreSQL connection URL; empty value uses SQLite |
| `STORAGE_BACKEND` | `apps.core.storage.PrivateLocalStorage` or `apps.core.storage.PrivateS3Storage` |
| `PRIVATE_STORAGE_DIR` | Local private object directory |
| `AWS_STORAGE_BUCKET_NAME` | Private S3 bucket when using the S3 backend |
| `REDIS_URL` | Celery broker and result backend |
| `USE_CELERY` | Enables worker dispatch instead of eager execution |
| `MAX_UPLOAD_BYTES` | Per-file upload limit, default 50 MB |
| `DEFAULT_WORKSPACE_QUOTA_BYTES` | Default workspace quota, default 10 GB |
| `DRF_ANON_RATE` | Anonymous API throttle rate |
| `DRF_USER_RATE` | Authenticated API throttle rate |
| `LOG_LEVEL` | Application log level |
| `LOG_FORMAT` | `json` or `verbose` rotating file log format |

## Maintenance

```powershell
python manage.py recompute_usage
python manage.py purge_expired_shares
```

`recompute_usage` rebuilds storage counters from persisted records. `purge_expired_shares` revokes expired links and direct grants and writes audit events. Both are registered as Celery tasks and scheduled by Celery beat.

## Repository layout

```text
CLOUD-DESK/
├── Cloud-Desk/
│   ├── apps/
│   │   ├── accounts/
│   │   ├── ai/
│   │   ├── audit/
│   │   ├── core/
│   │   ├── files/
│   │   ├── notifications/
│   │   ├── sharing/
│   │   └── workspaces/
│   ├── config/
│   ├── docs/
│   ├── static/
│   ├── templates/
│   ├── manage.py
│   ├── requirements.txt
│   └── docker-compose.yml
├── .github/workflows/ci.yml
├── LICENSE
└── README.md
```

## Documentation

- [Architecture diagram](docs/ARCHITECTURE.md)
- [Database ER diagram](docs/DATABASE_ER.md)
- [Installation and deployment guide](docs/DEPLOYMENT.md)
- [API reference](docs/API.md)

## License

MIT License. Copyright (c) 2026 N J Bala Manikantan. See [LICENSE](LICENSE).
