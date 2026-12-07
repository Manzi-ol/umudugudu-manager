web: python manage.py migrate --noinput && python manage.py ensure_superuser && gunicorn config.wsgi:application --workers 2 --timeout 60
