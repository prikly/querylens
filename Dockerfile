FROM node:22-alpine AS frontend-build
WORKDIR /web
COPY frontend/package*.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

FROM python:3.12-slim
WORKDIR /app

COPY pyproject.toml README.md ./
COPY src/ ./src/
RUN pip install --no-cache-dir -e .

COPY --from=frontend-build /web/dist ./frontend/dist
COPY scripts/ ./scripts/

EXPOSE 8000
CMD ["uvicorn", "querylens.app:app", "--host", "0.0.0.0", "--port", "8000"]
