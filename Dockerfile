FROM node:24-slim AS frontend
WORKDIR /build
COPY frontend/package*.json ./
RUN npm ci
COPY frontend/ .
RUN npm run build

FROM python:3.14.6-slim
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt \
    && useradd --create-home --uid 10001 booktures \
    && mkdir -p /data/books \
    && chown -R booktures:booktures /data
COPY src/ src/
COPY --from=frontend /build/dist frontend/dist/
USER booktures
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=30s CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=4)"
CMD ["python","-m","uvicorn","src.deployment:production_app","--factory","--host","0.0.0.0","--port","8000","--workers","1"]
