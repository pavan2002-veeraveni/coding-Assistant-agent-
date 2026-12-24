# Hardened execution sandbox for Topic 9 Coding Assistant
# Runs pytest on untrusted code as a non-root user with no network and read-only rootfs.

FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

RUN pip install --no-cache-dir pytest==8.3.5

RUN groupadd --gid 10001 sandboxuser \
    && useradd --uid 10001 --gid 10001 --no-create-home --shell /usr/sbin/nologin sandboxuser \
    && mkdir -p /work /repo \
    && chown 10001:10001 /work

WORKDIR /work
USER 10001:10001

CMD ["pytest", "-q"]
