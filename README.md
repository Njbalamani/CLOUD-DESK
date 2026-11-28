# CLOUD-DESK

[![CI](https://github.com/Njbalamani/CLOUD-DESK/actions/workflows/ci.yml/badge.svg)](https://github.com/Njbalamani/CLOUD-DESK/actions/workflows/ci.yml)

CloudDesk is a private-by-default document workspace built with Django, Django REST Framework, PostgreSQL, Celery and Redis. This repository contains the complete application under [`Cloud-Desk/`](Cloud-Desk/README.md).

**Maintainer:** N J Bala Manikantan

## Repository overview

```mermaid
flowchart LR
    A[Repository root] --> B[Cloud-Desk application]
    A --> C[CI workflow]
    A --> D[License]
    B --> E[Django apps + config]
    B --> F[Templates + static assets]
    B --> G[Architecture, API and deployment docs]
    B --> H[Docker Compose stack]
```

## What is included

- Secure file storage with private object keys and no public media URLs
- Workspace roles, explicit file permissions and controlled share links
- Version history, trash, restore and real storage usage analytics
- Grounded local document AI with source-backed answers
- Notifications, audit trail, CSV export and branded error pages
- Dependency-free responsive UI with nonce-based CSP
- Docker Compose stack, health check, Celery worker and beat scheduler
- GitHub Actions CI for tests, lint, format, compile and migration checks

## Quick start

```powershell
git clone https://github.com/Njbalamani/CLOUD-DESK.git
cd CLOUD-DESK\Cloud-Desk
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
copy .env.example .env
python manage.py migrate
python manage.py createsuperuser
python manage.py runserver
```

Open `http://127.0.0.1:8000/`.

## Documentation

- [Full project README](Cloud-Desk/README.md)
- [Architecture and flow diagrams](Cloud-Desk/docs/ARCHITECTURE.md)
- [Database ER diagram](Cloud-Desk/docs/DATABASE_ER.md)
- [Deployment guide](Cloud-Desk/docs/DEPLOYMENT.md)
- [API reference](Cloud-Desk/docs/API.md)

## License

MIT License. Copyright (c) 2026 N J Bala Manikantan. See [LICENSE](LICENSE).
