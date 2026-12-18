FROM python:3.12-slim-bookworm
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 HSTU_STATE=/var/lib/hstu
WORKDIR /srv/hstu
RUN apt-get update && apt-get install -y --no-install-recommends poppler-utils && rm -rf /var/lib/apt/lists/*
COPY cms/requirements.lock /tmp/hstu-requirements.lock
RUN python -m pip install --no-cache-dir -r /tmp/hstu-requirements.lock
COPY . .
RUN groupadd --gid 10001 hstu && useradd --uid 10001 --gid hstu --no-create-home hstu && install -d -m 0700 -o hstu -g hstu /var/lib/hstu
USER 10001:10001
EXPOSE 8080
CMD ["python","-m","cms","serve","--bind","0.0.0.0","--port","8080"]
