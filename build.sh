#!/usr/bin/env bash
# Run on every deploy (Render, Railway, etc.): install, collect files, update the database,
# and make sure the doctor's login exists.
set -o errexit

pip install -r requirements.txt
python manage.py collectstatic --noinput
python manage.py migrate --noinput

# Creates the first login from DJANGO_SUPERUSER_USERNAME / _PASSWORD / _EMAIL.
# If the user already exists this does nothing (the error is expected and ignored).
if [ -n "$DJANGO_SUPERUSER_USERNAME" ] && [ -n "$DJANGO_SUPERUSER_PASSWORD" ]; then
  python manage.py createsuperuser --noinput || true
fi
