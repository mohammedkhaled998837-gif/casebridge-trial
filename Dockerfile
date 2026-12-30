# Casebridge CLI image. The database lives on a volume at /data;
# it identifies clients, so the container runs as a non-root user
# and the database file is created 0600.
FROM python:3.12-slim

ENV PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    CASEBRIDGE_LOG_LEVEL=WARNING

WORKDIR /app
COPY pyproject.toml README.md ./
COPY src ./src
RUN pip install --no-cache-dir . \
    && useradd --create-home --uid 10001 casebridge \
    && mkdir -p /data \
    && chown casebridge:casebridge /data

USER casebridge
VOLUME ["/data"]

HEALTHCHECK --interval=60s --timeout=10s --retries=3 \
    CMD casebridge --db /data/clinic.db health > /dev/null || exit 1

ENTRYPOINT ["casebridge", "--db", "/data/clinic.db"]
CMD ["health"]
