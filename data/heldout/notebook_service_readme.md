# Notebook Service

Notebook Service hosts shared Jupyter notebooks for the data team. It is a Flask 3.0 application backed by SQLite in development and MySQL 8.0 in production, with SQLAlchemy 2.0 as the ORM.

## Requirements

- Python 3.11 or higher
- Node.js 18 for building the frontend assets
- Redis 6.2 for session caching

The frontend is built with Vue.js 3.3 and bundled with Vite 5.0.

## Setup

Run pip install -r requirements.txt and then flask db upgrade. Copy config.example.ini to config.ini and edit it. Set SECRET_KEY to a random string and set NOTEBOOK_ROOT=/srv/notebooks.

## Known Problems

- sqlalchemy.exc.OperationalError is raised if MySQL is unreachable.
- Uploading files larger than 50 MB fails with "413 Request Entity Too Large" from Nginx.
- KeyError: 'kernel_id' appears when a kernel is restarted during execution.
