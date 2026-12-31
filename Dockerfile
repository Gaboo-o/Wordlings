FROM node:24-bookworm-slim AS frontend
WORKDIR /app/frontend
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

FROM python:3.12-slim-bookworm AS backend
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 WEB_DIST=/app/frontend/dist
WORKDIR /app/backend
COPY backend/requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt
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
