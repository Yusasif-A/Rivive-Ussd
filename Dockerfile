# One container runs both Rivive processes (start.sh):
#   agent : python rivive_agent.py start      - answers calls via LiveKit
#   web   : uvicorn web.server:app on $PORT    - page + LiveKit tokens
FROM python:3.12-slim

RUN apt-get update && apt-get install -y --no-install-recommends \
        ca-certificates \
        curl \
        libgomp1 \
    && rm -rf /var/lib/apt/lists/*

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

# Requirements before the source, so editing a prompt does not reinstall
# everything. The LiveKit family is pinned together in requirements.txt.
COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

RUN useradd --create-home --uid 1000 rivive && chown -R rivive:rivive /app
COPY --chown=rivive:rivive . .
USER rivive

# Bake the VAD / turn-detector model files into the image, so the first call
# after a deploy does not wait for a download. Needs no secrets.
RUN python rivive_agent.py download-files

# Windows checkouts can turn start.sh into CRLF, which bash refuses to run.
RUN sed -i 's/$//' start.sh

EXPOSE 8000
CMD ["bash", "start.sh"]
