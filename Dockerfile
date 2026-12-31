FROM node:24-bookworm-slim AS frontend
WORKDIR /app/frontend
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

# The slim (runtime) target can run on Cloudflare or with AI off.
# Keep the local model in cached layers independent of application changes.
FROM python:3.12-slim-bookworm AS weights
COPY backend/fetch_model.py /fetch_model.py
RUN python /fetch_model.py /models

FROM python:3.12-slim-bookworm AS base
WORKDIR /app/backend
# Psycopg's bundled OpenSSL can look outside Debian's CA directory.
# Both the setup container and Render use sslrootcert=system.
ENV SSL_CERT_FILE=/etc/ssl/certs/ca-certificates.crt PGCONNECT_TIMEOUT=15
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 WEB_DIST=/app/frontend/dist
COPY backend/requirements.txt ./
RUN test -s "$SSL_CERT_FILE" && pip install --no-cache-dir -r requirements.txt

FROM base AS local-libs
COPY backend/requirements-local.txt ./
RUN apt-get update && apt-get install -y --no-install-recommends libgomp1 && rm -rf /var/lib/apt/lists/* \
    && pip install --no-cache-dir -r requirements-local.txt
COPY --from=weights /models /models

FROM local-libs AS local
COPY backend/ ./
COPY --from=frontend /app/frontend/dist /app/frontend/dist
USER 10001:10001
EXPOSE 8080
CMD ["gunicorn", "--no-control-socket", "--preload", "--bind", "0.0.0.0:8080", "--workers", "2", "wordlings:create_app()"]

FROM base AS backend
COPY backend/ ./
COPY --from=frontend /app/frontend/dist /app/frontend/dist

FROM backend AS tests
COPY docs/openapi.json /app/docs/openapi.json
RUN pip install --no-cache-dir -r requirements-dev.txt
USER 10001:10001
CMD ["python", "-m", "pytest", "-q", "-p", "no:cacheprovider"]

FROM backend AS runtime
USER 10001:10001
EXPOSE 8080
CMD ["gunicorn", "--no-control-socket", "--preload", "--bind", "0.0.0.0:8080", "--workers", "2", "wordlings:create_app()"]
