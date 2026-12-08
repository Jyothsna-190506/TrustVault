# TrustVault backend-only image (Python 3.13 + Django + Gunicorn + WhiteNoise)
# Frontend is built and served separately on Vercel.
FROM python:3.13-slim AS runtime

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app/backend

COPY backend/requirements.txt ./requirements.txt
RUN pip install --no-cache-dir --upgrade pip \
    && pip install --no-cache-dir -r requirements.txt

COPY backend/ ./

# Collect Django Admin and DRF static assets at build time using a transient placeholder
# secret (never stored in ENV; runtime DJANGO_SECRET_KEY comes from Render environment).
RUN DJANGO_DEBUG=False \
    DJANGO_SECRET_KEY=build-only-collectstatic-placeholder \
    python manage.py collectstatic --noinput

# Drop root privileges for runtime
RUN adduser --disabled-password --gecos "" appuser \
    && chown -R appuser:appuser /app
USER appuser

EXPOSE 8000

CMD ["sh", "-c", "python manage.py migrate --noinput && exec gunicorn config.wsgi:application --bind 0.0.0.0:${PORT:-8000} --workers 2 --threads 4 --timeout 60"]
