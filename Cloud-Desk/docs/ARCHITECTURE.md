# CloudDesk architecture

```mermaid
flowchart TB
    subgraph Browser["Browser / API client"]
        UI["Premium UI<br/>HTML · CSS · dependency-free JS"]
        CHART["CSS charts · CSS storage ring · vanilla toasts"]
    end

    subgraph Django["Django application"]
        WEB["Web views"]
        API["REST API v1"]
        AUTH["Token / session auth"]
        PERM["Central permission policy"]
        FILES["File + version services"]
        SHARE["Sharing services"]
        AI["Grounded NLP services"]
        ANALYTICS["Storage analytics"]
        AUDIT["Audit middleware + logs"]
        NOTIFY["Notifications"]
    end

    subgraph Data["Data + async"]
        PG[("PostgreSQL")]
        REDIS[("Redis")]
        CELERY["Celery worker"]
    end

    subgraph Storage["Private object layer"]
        LOCAL["Private filesystem"]
        S3["Private S3 / compatible bucket"]
    end

    UI --> WEB
    UI --> API
    CHART --> UI
    API --> AUTH
    API --> PERM
    API --> FILES
    API --> SHARE
    API --> AI
    API --> ANALYTICS
    WEB --> API
    PERM --> PG
    FILES --> PG
    FILES --> LOCAL
    FILES --> S3
    SHARE --> PG
    AI --> PG
    AI --> LOCAL
    AI --> S3
    ANALYTICS --> PG
    AUDIT --> PG
    NOTIFY --> PG
    FILES --> REDIS
    REDIS --> CELERY
    CELERY --> AI
```

## Request flow for a private download

```mermaid
sequenceDiagram
    participant Client
    participant API as DRF view
    participant Policy as Permission policy
    participant Storage as Private storage backend
    participant Audit as Audit log

    Client->>API: GET /files/{id}/download/
    API->>Policy: can_view_file(user, file)
    alt authorized
        API->>Storage: read(storage_key)
        Storage-->>API: bytes
        API->>Audit: record file.downloaded
        API-->>Client: authorized attachment response
    else unauthorized
        API-->>Client: 403 / 404 without content
    end
```

## Deployment modes

- **Development:** SQLite, local private directory, eager document extraction.
- **Docker:** PostgreSQL + Redis + gunicorn + Celery worker, local private volume.
- **Production cloud:** PostgreSQL, Redis, private S3 bucket, TLS termination, Gunicorn/Uvicorn workers and a separate Celery worker.
