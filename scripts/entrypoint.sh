#!/bin/bash
set -e
cd /code
# Convert Railway postgres URL to asyncpg form if needed
python scripts/fix_db_url.py
set -a
if [ -f /tmp/db.env ]; then . /tmp/db.env; fi
set +a
alembic upgrade head
exec python main.py
