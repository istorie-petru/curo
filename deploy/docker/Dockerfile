# Build context is the REPO ROOT (see docker-compose.yml's `context: ../..`)
# -- the root pyproject.toml declares webapp/ as a uv workspace member, and
# uv.lock lives at the root, so both have to be present for `uv sync
# --frozen` to resolve the workspace at all.
FROM python:3.12-slim-trixie AS base

# tzdata lets TZ set the time zone reminders ring in, poppler-utils gives book search its pdftotext (MCP tools search_book and read_book), ocrmypdf with tesseract makes scanned PDFs
# searchable, syncthing brings music and books from your computer (more languages: add tesseract-ocr-<code> and set CC_OCR_LANGS), espeak-ng is the read-aloud voice and restic keeps the backups that store only differences. Calibre and
# LibreOffice Writer (to open Word, OpenDocument, RTF, CBR and CB7 books) are left out because they add well over a gigabyte;
# add `calibre libreoffice-writer` to this line to have them.
RUN apt-get update && apt-get install -y --no-install-recommends tzdata poppler-utils ocrmypdf tesseract-ocr tesseract-ocr-eng espeak-ng syncthing ffmpeg restic \
    && rm -rf /var/lib/apt/lists/* \
    && pip install --no-cache-dir uv

WORKDIR /app

# Dependency layer first (cache-friendly): only pyproject.toml/uv.lock, no
# app source yet, so editing src/ doesn't bust this layer's cache.
COPY pyproject.toml uv.lock /app/
COPY webapp/pyproject.toml /app/webapp/pyproject.toml
# g++ only while the dependencies install: a few (mojimoji) have no wheel for arm64 and build from source.
RUN apt-get update && apt-get install -y --no-install-recommends g++ \
    && cd webapp && uv sync --frozen --no-dev --no-install-project \
    && apt-get purge -y --auto-remove g++ && rm -rf /var/lib/apt/lists/*

COPY webapp/src /app/webapp/src
RUN cd webapp && uv sync --frozen --no-dev

# Default banner/avatar photos (src/main.py's _seed_default_media reads
# these from ../../assets relative to webapp/src, i.e. /app/assets here).
COPY assets /app/assets

WORKDIR /app/webapp
# Everything Curo keeps (the database, notes, files, backups) is in /data: the one volume to keep and to back up.
ENV CURO_DATA=/data
# Reachable from outside the container, and a first visit goes to the setup page that makes the sign-in.
ENV CURO_HOST=0.0.0.0
ENV CURO_DEPLOY_MODE=production
VOLUME ["/data"]
EXPOSE 8300

HEALTHCHECK --interval=30s --timeout=5s --start-period=60s --retries=3 \
  CMD python3 -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8300/health', timeout=4)"

CMD ["uv", "run", "--no-sync", "python", "-m", "src.main"]
