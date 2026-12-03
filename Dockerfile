FROM python:3.13-slim

ARG BROEDEN_SOURCE_COMMIT=""
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    BROEDEN_SOURCE_COMMIT=${BROEDEN_SOURCE_COMMIT}

RUN apt-get update \
    && apt-get install -y --no-install-recommends ca-certificates sqlite3 \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

COPY requirements.txt ./
RUN python -m pip install --no-cache-dir -r requirements.txt

COPY . .
RUN chmod +x scripts/container_start.sh

EXPOSE 3000

CMD ["/app/scripts/container_start.sh"]
