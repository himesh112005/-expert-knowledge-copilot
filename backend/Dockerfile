# =============================================================================
# FastAPI Backend Dockerfile (Multi-Stage Build)
# =============================================================================

# -- Stage 1: Builder ---------------------------------------------------------
FROM python:3.11-slim AS builder

WORKDIR /app

# Build dependencies: gcc/g++ for compilation, libpq-dev for psycopg2
RUN apt-get update && apt-get install -y --no-install-recommends \
    gcc g++ build-essential libpq-dev && \
    rm -rf /var/lib/apt/lists/*

# Install PyTorch CPU first
COPY requirements.txt .
RUN pip install --no-cache-dir torch --index-url https://download.pytorch.org/whl/cpu

# Install remaining Python packages and touch Prophet cmdstan makefile
RUN pip install --no-cache-dir -r requirements.txt && \
    touch /usr/local/lib/python3.11/site-packages/prophet/stan_model/cmdstan-2.33.1/makefile

# Download spaCy model
RUN pip install --no-cache-dir --default-timeout=300 --retries=5 https://github.com/explosion/spacy-models/releases/download/en_core_web_sm-3.7.1/en_core_web_sm-3.7.1-py3-none-any.whl

# -- Stage 2: Runtime ---------------------------------------------------------
FROM python:3.11-slim AS runtime

WORKDIR /app

# Minimal runtime libraries: libpq5 for Postgres client, libgomp1 for OpenMP/PyTorch/Stan, curl for healthcheck
RUN apt-get update && apt-get install -y --no-install-recommends \
    libpq5 libgomp1 curl && \
    rm -rf /var/lib/apt/lists/*

# Copy compiled Python packages and CLI binaries from builder
COPY --from=builder /usr/local/lib/python3.11/site-packages /usr/local/lib/python3.11/site-packages
COPY --from=builder /usr/local/bin /usr/local/bin

# Copy application source code
COPY . .

# Make entrypoint executable
RUN chmod +x /app/entrypoint.sh

EXPOSE 8000

ENTRYPOINT ["/app/entrypoint.sh"]
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--reload"]
