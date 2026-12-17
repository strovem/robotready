FROM node:24-bookworm-slim AS bundle
WORKDIR /app/web
COPY web/package*.json web/index.html web/tsconfig.json ./
RUN --mount=type=bind,source=.,target=/src --mount=type=secret,id=ca,target=/etc/ssl/certs/ca-certificates.crt \
    NODE_EXTRA_CA_CERTS=/etc/ssl/certs/ca-certificates.crt npm ci --ignore-scripts && \
    cp -r /src/web/src /src/web/scripts . && npm run build && \
    mkdir -p /bundle/web /bundle/backend /bundle/data && cp -r dist /bundle/web/ && \
    cp -r /src/backend/robotready /bundle/backend/ && \
    cp -r /src/data/synthetic /src/data/osm /src/data/geo_samples /src/data/manifests /bundle/data/ && \
    chmod -R a+rX /bundle

FROM python:3.12-slim-bookworm
ENV PYTHONDONTWRITEBYTECODE=1 ROBOTREADY_PUBLIC_DEMO=1
WORKDIR /app/backend
RUN --mount=type=bind,source=backend/requirements.lock.txt,target=/requirements.txt --mount=type=secret,id=ca,target=/etc/ssl/certs/ca-certificates.crt \
    PIP_CERT=/etc/ssl/certs/ca-certificates.crt pip install --no-cache-dir -r /requirements.txt && pip check
COPY --from=bundle /bundle /app
USER 65532:65532
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health',timeout=3)"
CMD ["uvicorn","robotready.api.app:app","--host","0.0.0.0","--limit-concurrency","16","--no-access-log"]
