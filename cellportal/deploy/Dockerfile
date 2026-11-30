# The portal as a container, for salmobase's server (docs/SALMOBASE.md; G, 2026-11-30: "Serve the datafiles on
# salmobase, but have a docker image as a github release, the same way as salmo-snp does it"): a tagged version of
# the salmo-cells package, served by gunicorn under /cells/, its static files too. The data root is not in the image.
# The portal reads it where it is published, a folder mounted read only at /data, and the browser fetches its files
# from CELLPORTAL_DATA_URL: on salmobase, Apache serves them as datafiles (compose.salmobase.yml). Built from the
# committed code of a tag:
#   bash cellportal/deploy/salmobase.sh image <version>     (the release workflow does it for each vX.Y.Z tag)
# On your own computer, the portal serving a data root (celldata publish) itself, at http://127.0.0.1:8000/cells/:
#   docker run --rm -p 127.0.0.1:8000:8000 -v "$PWD/data/published:/data:ro" -e CELLPORTAL_SERVE_DATA=1 \
#     -e DJANGO_ALLOWED_HOSTS=127.0.0.1 salmo-cells:<version>
FROM python:3.13-slim
# 3.13: the Python the tests run on (.github/workflows/tests.yml)
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 \
    DJANGO_SETTINGS_MODULE=cellsite.settings DJANGO_DEBUG=0 \
    DJANGO_STATIC_ROOT=/app/static CELLPORTAL_SERVE_STATIC=1 \
    CELLPORTAL_DATA_ROOT=/data CELLPORTAL_SERVE_DATA=0
COPY cellportal /src/cellportal
# The portal runs as an ordinary user, with a home: gunicorn keeps its control socket there
RUN pip install --no-cache-dir /src/cellportal gunicorn \
    && rm -rf /src \
    && DJANGO_SECRET_KEY=build python -m django collectstatic --noinput -v 0 \
    && useradd --uid 1000 --create-home --shell /usr/sbin/nologin cells
USER cells
WORKDIR /app
EXPOSE 8000
# The health page answers 200 when the data root has datasets and genes, 503 when it has none (a wrong mount)
HEALTHCHECK --interval=1m --timeout=10s --start-period=30s \
  CMD python -c "import os, urllib.request; host = os.environ.get('DJANGO_ALLOWED_HOSTS', 'localhost').split(',')[0]; \
urllib.request.urlopen(urllib.request.Request('http://127.0.0.1:8000/cells/health/', headers={'Host': host}), timeout=8)"
# A secret key of its own at each start unless one is given: the portal keeps no sessions, and its one form (the atlas
# editor) is off here. Two workers of four threads; DuckDB's limits per query are CELLPORTAL_DUCKDB_MEMORY and _THREADS.
CMD ["sh", "-c", "export DJANGO_SECRET_KEY=${DJANGO_SECRET_KEY:-$(python -c 'import secrets; print(secrets.token_urlsafe(50))')}; exec gunicorn cellsite.wsgi --bind 0.0.0.0:8000 --workers ${GUNICORN_WORKERS:-2} --threads 4 --timeout 120 --forwarded-allow-ips '*'"]
