# DA.HEMA Intelligence - container image for hosts that build from a Dockerfile.
#
# One process: the FastAPI app serves both the API and the web pages. The
# database file and any uploaded material live under /data, which is where a
# host mounts its volume, so a redeploy does not lose them.
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PYTHONPATH=/app/backend \
    PORT=8000

WORKDIR /app

# Dependencies first, so a code change does not reinstall them.
COPY requirements.txt ./
RUN pip install --upgrade pip && pip install -r requirements.txt

COPY . .

# The process runs as root on purpose. A host mounts its volume owned by root,
# and a non-root user then cannot create the database file on it: the container
# would start and immediately fail to write. Everything inside the image is this
# application and nothing else, and the volume is the only writable surface.
RUN mkdir -p /data

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=40s --retries=3 \
    CMD python -c "import os,urllib.request; urllib.request.urlopen('http://127.0.0.1:'+os.environ.get('PORT','8000')+'/health', timeout=4)"

# Migrations run before the app answers, then the server starts with proxy
# headers so links and redirects follow the public https address.
# One start script, with every step checked: it stops the container rather than
# serving a database that has no schema.
CMD ["sh", "scripts/container_start.sh"]
