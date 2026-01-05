FROM python:3.10

ENV PYTHONUNBUFFERED=1

WORKDIR /app/

# Install system dependencies for packages like opencv-python-headless
RUN apt-get update && \
    apt-get install -y --no-install-recommends \
        libgl1 \
        libglib2.0-0 \
        libsm6 \
        libxext6 \
        libxrender1 \
    && rm -rf /var/lib/apt/lists/*

# Install uv
# Ref: https://docs.astral.sh/uv/guides/integration/docker/#installing-uv
COPY --from=ghcr.io/astral-sh/uv:0.5.11 /uv /uvx /bin/

# Place executables in the environment at the front of the path
# Ref: https://docs.astral.sh/uv/guides/integration/docker/#using-the-environment
ENV PATH="/app/.venv/bin:$PATH"

# Compile bytecode
# Ref: https://docs.astral.sh/uv/guides/integration/docker/#compiling-bytecode
ENV UV_COMPILE_BYTECODE=1

# uv Cache
# Ref: https://docs.astral.sh/uv/guides/integration/docker/#caching
ENV UV_LINK_MODE=copy

# Copy configuration files first
COPY ./pyproject.toml ./uv.lock ./alembic.ini /app/

# Copy application code before syncing project
COPY ./app /app/app

COPY ./models /app/models

# Copy wheels directory before installing the local wheel file
COPY ./wheels /app/wheels

# Install build dependencies and all project dependencies in one step

RUN --mount=type=cache,target=/root/.cache/uv \
    pip install hatchling setuptools wheel && \
    uv sync --locked --no-install-project --no-build-isolation
    
ENV PYTHONPATH=/app

# Copy scripts directory
COPY ./scripts /app/scripts
RUN chmod +x /app/scripts/start-services.sh

# Expose port for the FastAPI application
EXPOSE 8000

CMD ["/app/scripts/start-services.sh"]
