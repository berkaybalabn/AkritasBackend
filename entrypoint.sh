#!/bin/sh
set -e

python manage.py migrate --noinput
python manage.py collectstatic --noinput
# Soru havuzu: tekrar çalıştırmak güvenli (soru metnine göre günceller)
python manage.py seed_questions

exec gunicorn config.wsgi:application \
    --bind 0.0.0.0:${PORT:-8080} \
    --workers 2 \
    --threads 4 \
    --timeout 60
