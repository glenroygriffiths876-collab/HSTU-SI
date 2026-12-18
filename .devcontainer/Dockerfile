FROM mcr.microsoft.com/devcontainers/python:3.3.4-3.12-bookworm
USER root
RUN apt-get update && apt-get install -y --no-install-recommends poppler-utils && rm -rf /var/lib/apt/lists/*
COPY cms/requirements.lock /tmp/hstu-requirements.lock
RUN python -m venv /opt/hstu-preview && /opt/hstu-preview/bin/pip install --no-cache-dir -r /tmp/hstu-requirements.lock
ENV PATH="/opt/hstu-preview/bin:${PATH}" PYTHONDONTWRITEBYTECODE=1
USER vscode
