# Nivesh for hosting (e.g. Render): builds the React frontend, then serves it and the API
# from one FastAPI process. The frontend is built for /apps/nivesh/ because the hub forwards
# that path here (see hub/vercel.json).

FROM node:22-slim AS web
WORKDIR /web
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/ ./
ARG VITE_BASE=/apps/nivesh/
ENV VITE_BASE=$VITE_BASE
RUN npm run build

FROM python:3.11-slim
WORKDIR /app
COPY backend/requirements.txt backend/requirements.txt
RUN pip install --no-cache-dir -r backend/requirements.txt
COPY backend backend
COPY --from=web /web/dist frontend/dist
WORKDIR /app/backend
# Render sets PORT; 10000 is its default.
CMD ["sh", "-c", "uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-10000}"]
