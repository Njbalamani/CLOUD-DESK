# Installation and deployment guide

## 1. Local development

```powershell
cd CloudDesk
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
copy .env.example .env
python manage.py migrate
python manage.py createsuperuser
python manage.py runserver
```

With an empty `DATABASE_URL`, CloudDesk uses SQLite at `db.sqlite3`. Files are written to `private_storage/`, which is never exposed through `MEDIA_URL`. Celery runs eagerly by default, so Redis is not required for local development.

## 2. Docker stack

```powershell
docker compose up --build
```

Services:

| Service | Role |
| --- | --- |
| `web` | Gunicorn + Django on port 8000 |
| `db` | PostgreSQL 16 |
| `redis` | Celery broker and result backend |
| `celery` | Background document extraction worker |
| `beat` | Periodic expired-share purge and usage recomputation |

Volumes persist PostgreSQL data, private objects and collected static files. On first start, migrations and static collection run automatically.

## 3. Production checklist

1. Generate a strong `DJANGO_SECRET_KEY` and store it in a secret manager.
2. Set `DJANGO_DEBUG=false`, accurate `DJANGO_ALLOWED_HOSTS`, `CSRF_TRUSTED_ORIGINS`, enable secure cookies plus TLS redirects, and set `SECURE_HSTS_SECONDS` with HSTS subdomains/preload once TLS is verified.
3. Use PostgreSQL and Redis with network access restricted to the application services.
4. Prefer `apps.core.storage.PrivateS3Storage` with a bucket that has no public access policy. Enable bucket encryption and versioning.
5. Run a dedicated Celery worker with `USE_CELERY=true` and `CELERY_TASK_ALWAYS_EAGER=false`.
6. Serve static files from the same origin, or add the trusted static host to the Content-Security-Policy; keep private objects behind the application.
7. Put CloudDesk behind HTTPS (nginx, Caddy, or a managed load balancer).
8. Back up PostgreSQL and the private bucket/directory on a schedule. Test restores.
9. Monitor `logs/clouddesk.log`, Celery failures, storage quota alerts and audit logs.
10. Run `python manage.py check --deploy` before release.

## 4. S3-compatible storage

Set these environment variables:

```text
STORAGE_BACKEND=apps.core.storage.PrivateS3Storage
AWS_STORAGE_BUCKET_NAME=your-private-bucket
AWS_PRIVATE_KEY_PREFIX=private/
AWS_S3_REGION_NAME=us-east-1
AWS_ACCESS_KEY_ID=...
AWS_SECRET_ACCESS_KEY=...
AWS_S3_ENDPOINT_URL=https://your-compatible-endpoint
```

The bucket must remain private. CloudDesk writes with SSE-S3 and returns only permission-checked application download responses or short-lived presigned URLs.

## 5. Useful commands

```powershell
python manage.py makemigrations
python manage.py migrate
python manage.py collectstatic --noinput
python manage.py test
python manage.py shell
celery -A config worker --loglevel=info
```

## 6. Upgrade procedure

1. Stop the web and Celery processes.
2. Install the new requirements.
3. Run `python manage.py migrate`.
4. Run `python manage.py collectstatic --noinput`.
5. Restart web and Celery.
6. Verify the health of uploads, downloads and extraction on a test file.
