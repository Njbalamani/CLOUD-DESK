# CloudDesk API reference

Base URL: `/api/v1/`

Authentication uses Django REST Framework tokens. Send `Authorization: Token <key>` for all authenticated endpoints. Browser pages use session authentication and CSRF tokens automatically.

## Conventions

- JSON request bodies except file uploads, which use `multipart/form-data`.
- Errors are returned as `{"error": {"code": "...", "message": "...", "details": {}}}`.
- UUID path parameters are shown as `{id}`.
- `workspace_id` may be supplied as a query parameter or JSON field. If omitted, the first accessible workspace is used.

## Auth

| Method | Path | Description |
| --- | --- | --- |
| POST | `/auth/register/` | Create user, token and private workspace |
| POST | `/auth/login/` | Exchange email/password for token |
| POST | `/auth/logout/` | Delete current token |
| GET/PATCH | `/auth/profile/` | Read/update profile |
| POST | `/auth/password/change/` | Change password |
| POST | `/auth/token/rotate/` | Issue a new API token and invalidate the old one |
| GET | `/auth/data/export/` | Download personal data as JSON |

## Files and folders

| Method | Path | Description |
| --- | --- | --- |
| GET/POST | `/files/` | List accessible files / upload file or new version |
| GET/PATCH/DELETE | `/files/{id}/` | Metadata, rename/move, soft delete |
| GET | `/files/{id}/download/` | Authorized binary download |
| GET | `/files/{id}/preview/` | Authorized inline preview |
| GET/PATCH | `/files/{id}/metadata/` | Read/update metadata |
| GET | `/files/{id}/versions/` | Version history |
| POST | `/files/{id}/versions/{version_id}/restore/` | Restore version as new version |
| GET/POST | `/files/folders/` | List/create folders |
| GET/PATCH/DELETE | `/files/folders/{id}/` | Folder operations |
| GET/POST | `/files/{id}/comments/` | List/create grounded discussion comments |
| DELETE | `/files/{id}/comments/{comment_id}/` | Delete own comment or any comment as manager |
| GET | `/files/shared/` | Files explicitly shared with the current user |
| GET | `/files/favorites/` | Favorite files |
| GET/POST | `/files/{id}/favorite/` | Read/toggle favorite status |
| POST | `/files/bulk-download/` | Download up to 50 files as a ZIP (`ids`) |
| POST | `/files/bulk/` | Bulk `trash` or `move` up to 100 files (`ids`, `action`, `folder_id`) |
| GET | `/files/search/?q=` | Name/metadata search |
| GET | `/files/trash/` | Soft-deleted files and folders |
| POST | `/files/trash/restore/` | Restore an item |
| DELETE | `/files/{id}/purge/` | Permanently delete a trashed file |
| GET | `/files/storage/` | Real storage counters |

Upload fields: `file` (required), `workspace_id`, `folder_id`, `name`, `file_id` (for a new version), `change_note`.

## Sharing

| Method | Path | Description |
| --- | --- | --- |
| GET/POST | `/sharing/links/` | List/create controlled links |
| DELETE | `/sharing/links/{id}/` | Revoke link |
| GET/POST | `/sharing/permissions/` | List/grant user permissions |
| DELETE | `/sharing/permissions/{id}/` | Revoke permission |
| GET | `/sharing/events/` | Sharing activity |
| GET | `/sharing/public/{token}/` | Resolve a link (password header `X-Share-Password`) |
| GET | `/sharing/public/{token}/download/` | Authorized public download |

Link creation fields: `file_id`, `label`, `permission`, `password`, `expires_in_hours`, `max_views`, `max_downloads`. The raw token is returned only in the create response.

## AI

| Method | Path | Description |
| --- | --- | --- |
| POST | `/ai/extract/` | Extract text for a file version |
| POST | `/ai/analyze/` | `analysis_type` = `summary`, `topics`, `description`, or `answer` with `question` |
| GET | `/ai/search/?q=` | Grounded natural-language search |
| GET | `/ai/history/{id}/` | Stored analysis results |

## Analytics, notifications and audit

| Method | Path | Description |
| --- | --- | --- |
| GET | `/analytics/dashboard/` | Dashboard aggregates for accessible workspaces |
| GET | `/analytics/storage/` | Storage totals |
| GET | `/notifications/` | Inbox with `unread_count` |
| PATCH | `/notifications/{id}/` | Mark read/unread |
| POST | `/notifications/read-all/` | Mark all read |
| GET | `/audit/` | Filterable audit trail |
| GET | `/audit/?export=csv` | CSV export of the filtered trail (max 5,000 rows) |
| GET | `/health/` | Database-backed service health |
