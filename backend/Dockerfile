# Image du back-end Teachers : Django (gunicorn), worker et beat Celery.
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app
RUN useradd --create-home --uid 1000 teachers

COPY requirements.txt .
RUN pip install -r requirements.txt

COPY --chown=teachers:teachers . .
RUN mkdir -p /app/staticfiles /app/private_media && chown -R teachers:teachers /app/staticfiles /app/private_media

USER teachers
EXPOSE 8000
# Commande par défaut : le site. Le worker et le beat utilisent la même image avec une autre commande.
CMD ["sh", "-c", "python manage.py migrate --noinput && python manage.py collectstatic --noinput && gunicorn config.wsgi:application --bind 0.0.0.0:8000 --workers ${GUNICORN_WORKERS:-3} --timeout 90 --access-logfile -"]
