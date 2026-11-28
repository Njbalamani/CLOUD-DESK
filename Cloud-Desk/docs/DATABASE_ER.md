# CloudDesk database ER diagram

```mermaid
erDiagram
    USERS ||--o{ WORKSPACES : owns
    USERS ||--o{ WORKSPACE_MEMBERS : joins
    WORKSPACES ||--o{ WORKSPACE_MEMBERS : has
    WORKSPACES ||--o{ FOLDERS : contains
    WORKSPACES ||--o{ FILES : contains
    WORKSPACES ||--o| STORAGE_USAGE : measured_by
    FOLDERS ||--o{ FOLDERS : nests
    FOLDERS ||--o{ FILES : contains
    FILES ||--o{ FILE_VERSIONS : has
    FILES ||--o| FILE_METADATA : described_by
    FILES ||--o{ FILE_COMMENTS : discussed_in
    USERS ||--o{ FILE_COMMENTS : writes
    FILES ||--o{ FILE_FAVORITES : starred_by
    USERS ||--o{ FILE_FAVORITES : stars
    FILES ||--o{ SHARING_LINKS : shared_by
    FILES ||--o{ FILE_PERMISSIONS : grants
    FILES ||--o{ DOCUMENT_EXTRACTIONS : yields
    FILES ||--o{ AI_ANALYSIS_RESULTS : analyzed_by
    FILES ||--o{ NOTIFICATIONS : mentions
    FILES ||--o{ AUDIT_LOGS : targets
    FILE_VERSIONS ||--o{ DOCUMENT_EXTRACTIONS : extracted_from
    DOCUMENT_EXTRACTIONS ||--o{ AI_ANALYSIS_RESULTS : grounds
    SHARING_LINKS ||--o{ SHARING_EVENTS : records

    USERS {
        uuid id PK
        string email UK
        string role
        datetime created_at
    }
    WORKSPACES {
        uuid id PK
        uuid owner FK
        string name
        string slug UK
        bigint quota_bytes
    }
    WORKSPACE_MEMBERS {
        uuid id PK
        uuid workspace FK
        uuid user FK
        string role
        datetime joined_at
    }
    FOLDERS {
        uuid id PK
        uuid workspace FK
        uuid parent FK
        string name
        boolean is_deleted
    }
    FILES {
        uuid id PK
        uuid workspace FK
        uuid folder FK
        string name
        string storage_key UK
        string mime_type
        bigint size_bytes
        string checksum_sha256
        uuid current_version FK
        boolean is_deleted
    }
    FILE_VERSIONS {
        uuid id PK
        uuid file FK
        int version_number
        string storage_key UK
        bigint size_bytes
        string checksum_sha256
    }
    FILE_METADATA {
        uuid id PK
        uuid file FK
        string title
        string description
        json tags
    }
    FILE_COMMENTS {
        uuid id PK
        uuid file FK
        uuid author FK
        text body
        datetime created_at
    }
    FILE_FAVORITES {
        uuid file FK
        uuid user FK
        datetime created_at
    }
    SHARING_LINKS {
        uuid id PK
        uuid file FK
        string token_hash UK
        string permission
        datetime expires_at
        int view_count
        int download_count
        boolean revoked
    }
    FILE_PERMISSIONS {
        uuid id PK
        uuid file FK
        uuid user FK
        string permission
        boolean revoked
    }
    STORAGE_USAGE {
        uuid workspace FK
        bigint current_file_bytes
        bigint version_bytes
        int file_count
        int folder_count
        int shared_file_count
    }
    DOCUMENT_EXTRACTIONS {
        uuid id PK
        uuid file FK
        uuid version FK
        string status
        text extracted_text
        string content_checksum
    }
    AI_ANALYSIS_RESULTS {
        uuid id PK
        uuid file FK
        uuid extraction FK
        string analysis_type
        text content
        json grounded_sources
    }
    NOTIFICATIONS {
        uuid id PK
        uuid recipient FK
        string notification_type
        string title
        boolean is_read
    }
    AUDIT_LOGS {
        bigint id PK
        uuid actor FK
        uuid workspace FK
        uuid file FK
        string action
        json metadata
    }
    SHARING_EVENTS {
        uuid id PK
        uuid link FK
        uuid file FK
        string event_type
        datetime created_at
    }
```

## Design notes

- Resource IDs are UUIDs to avoid sequential enumeration.
- Deletion is soft for files and folders; object versions remain available for recovery until explicitly purged.
- `StorageUsage` is a cached aggregate rebuilt from `Files`/`FileVersions` after each mutation.
- `DocumentExtraction` is tied to a specific version and content checksum, so AI results always reference the exact analyzed text.
