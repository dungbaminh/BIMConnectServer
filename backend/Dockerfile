# syntax=docker/dockerfile:1

FROM node:20-alpine AS frontend
WORKDIR /src/web
COPY web/package.json web/package-lock.json ./
RUN npm ci
COPY web/ ./
RUN npm run build

FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    DATA_DIR=/data \
    IFCCONVERT=/opt/ifcconvert/IfcConvert \
    LD_LIBRARY_PATH=/opt/ifcconvert \
    USE_QUEUE=1

WORKDIR /app/backend

RUN apt-get update \
    && apt-get install -y --no-install-recommends unzip curl ca-certificates \
    && rm -rf /var/lib/apt/lists/*

COPY backend/requirements.txt /app/requirements.txt
RUN pip install --no-cache-dir -r /app/requirements.txt

ARG IFCCONVERT_VERSION=0.9.0post1
RUN curl -fsSL \
    "https://github.com/IfcOpenShell/IfcOpenShell/releases/download/ifcconvert-${IFCCONVERT_VERSION}/ifcconvert-${IFCCONVERT_VERSION}-linux64.zip" \
    -o /tmp/ifcconvert.zip \
    && mkdir -p /opt/ifcconvert \
    && unzip -q /tmp/ifcconvert.zip -d /tmp/ifcconvert-extract \
    && cp -r /tmp/ifcconvert-extract/* /opt/ifcconvert/ \
    && ln -sf /opt/ifcconvert/IfcConvert /usr/local/bin/ifcconvert \
    && rm -rf /tmp/ifcconvert.zip /tmp/ifcconvert-extract

COPY backend/ /app/backend/
COPY --from=frontend /src/web/dist /app/web/dist

RUN useradd --create-home --uid 1000 bimuser \
    && mkdir -p /data \
    && chown -R 1000:1000 /app /data
USER bimuser

EXPOSE 8000

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]