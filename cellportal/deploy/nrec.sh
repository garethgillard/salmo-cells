#!/usr/bin/env bash
# The salmo-cells demo on salmo-snp's NREC VM, beside the SNP portal: the same sites, under /cells/.
#   bash cellportal/deploy/nrec.sh <ssh host>        e.g.  bash cellportal/deploy/nrec.sh nrec
# From this Mac it sends main's code (git archive: the VM needs no key to the private repository) and the data root
# (data/published) to /srv/salmo-cells, installs the portal in its own venv and runs it with gunicorn on
# 127.0.0.1:8091 (systemd unit salmo-cells). It yields to the SNP portal, which shares the VM's 2 GB and its one CPU:
# a lower CPU priority (Nice=10), at most 600 MB of memory (systemd restarts it above that), and DuckDB at 256 MB and
# one thread per CPU, at most two. Caddy, which salmo-snp's deploy/nrec.sh set up, gets the /cells/ routes from
# /etc/caddy/salmo-cells.caddy, imported into each of its sites: the data root and the static files as files, the
# rest to the portal; salmo-snp's routes stay as they are. The Caddyfile is checked before Caddy reloads, and the
# previous one is put back if the check fails. salmo-snp's nrec.sh rewrites the Caddyfile: rerun this after it.
# Safe to rerun, for new code or a new data root. REF=<git ref> sends another commit than
# origin/main; DATA=<folder> another data root.
set -euo pipefail
HOST=$1
ROOT=$(cd "$(dirname "$0")/../.." && pwd)  # the salmo-cells repository
DATA=${DATA:-$ROOT/data/published}
[ -f "$DATA/catalog.json" ] || { echo "no data root at $DATA (celldata publish makes one)" >&2; exit 1; }
git -C "$ROOT" fetch -q origin
REF=${REF:-origin/main}
COMMIT=$(git -C "$ROOT" rev-parse --short "$REF")

ssh "$HOST" 'sudo mkdir -p /srv/salmo-cells/data && sudo chown "$USER" /srv/salmo-cells /srv/salmo-cells/data'
git -C "$ROOT" archive --format=tar "$REF" cellportal |
  ssh "$HOST" 'rm -rf /srv/salmo-cells/code && mkdir -p /srv/salmo-cells/code && tar -x -C /srv/salmo-cells/code'
rsync -az --delete "$DATA/" "$HOST:/srv/salmo-cells/data/"

ssh "$HOST" "COMMIT=$COMMIT bash -s" <<'REMOTE'
set -euo pipefail
cd /srv/salmo-cells
[ -d venv ] || python3 -m venv venv
venv/bin/pip install -q --upgrade pip
venv/bin/pip install -q --upgrade --upgrade-strategy eager gunicorn -e code/cellportal
[ -f secret_key ] || (umask 077 && python3 -c "import secrets; print(secrets.token_urlsafe(50))" > secret_key)
hosts=$(sed -n 's/^DJANGO_ALLOWED_HOSTS=//p' /srv/snpportal/env 2>/dev/null || true)  # the names of salmo-snp's sites
cat > env <<EOF
DJANGO_SETTINGS_MODULE=cellsite.settings
DJANGO_DEBUG=0
DJANGO_SECRET_KEY=$(cat secret_key)
DJANGO_ALLOWED_HOSTS=${hosts:-*}
DJANGO_STATIC_ROOT=/srv/salmo-cells/static
CELLPORTAL_DATA_ROOT=/srv/salmo-cells/data
CELLPORTAL_SERVE_DATA=0
CELLPORTAL_DUCKDB_MEMORY=256MB
CELLPORTAL_DUCKDB_THREADS=$(( $(nproc) < 2 ? $(nproc) : 2 ))
EOF
chmod 600 env
(set -a && . ./env && cd code/cellportal && ../../venv/bin/python manage.py collectstatic --noinput -v 0)
chmod 755 /srv/salmo-cells && chmod -R a+rX data static  # Caddy serves these two folders

sudo tee /etc/systemd/system/salmo-cells.service >/dev/null <<EOF
[Unit]
Description=salmo-cells portal (public demo, commit $COMMIT)
After=network.target
[Service]
User=$USER
WorkingDirectory=/srv/salmo-cells/code/cellportal
EnvironmentFile=/srv/salmo-cells/env
ExecStart=/srv/salmo-cells/venv/bin/gunicorn cellsite.wsgi --bind 127.0.0.1:8091 --workers 1 --threads 4 --timeout 120
Restart=always
Nice=10
MemoryMax=600M
[Install]
WantedBy=multi-user.target
EOF
sudo tee /etc/caddy/salmo-cells.caddy >/dev/null <<'EOF'
# salmo-cells under /cells/ (salmo-cells: cellportal/deploy/nrec.sh), imported into each site of the Caddyfile.
# All three are `handle` blocks, so Caddy tries the longest path first (it would try a `handle` before any
# `handle_path`, whatever the paths).
redir /cells /cells/
handle /cells/data/* {
	uri strip_prefix /cells/data
	root * /srv/salmo-cells/data
	header Cache-Control "public, max-age=604800"
	file_server
}
handle /cells/static/* {
	uri strip_prefix /cells/static
	root * /srv/salmo-cells/static
	file_server
}
handle /cells/* {
	reverse_proxy 127.0.0.1:8091
}
EOF
# one import line at the top of each site block (a line that opens a block without a tab before it)
sudo cp /etc/caddy/Caddyfile /etc/caddy/Caddyfile.before-salmo-cells
awk '$0 == "\timport /etc/caddy/salmo-cells.caddy" {next} {print} /^[^\t#].* \{$/ {print "\timport /etc/caddy/salmo-cells.caddy"}' \
  /etc/caddy/Caddyfile.before-salmo-cells | sudo tee /etc/caddy/Caddyfile >/dev/null
if ! sudo caddy validate --config /etc/caddy/Caddyfile --adapter caddyfile >/dev/null; then
  sudo cp /etc/caddy/Caddyfile.before-salmo-cells /etc/caddy/Caddyfile
  echo "Caddy's config with the /cells/ routes is not valid: the previous one is back, nothing changed" >&2
  exit 1
fi
sudo systemctl daemon-reload
sudo systemctl enable -q salmo-cells
sudo systemctl restart salmo-cells
name=${hosts%%,*}  # Django answers only the sites' names
for _ in $(seq 30); do curl -sf -o /dev/null -H "Host: ${name:-localhost}" http://127.0.0.1:8091/cells/health/ && break; sleep 1; done
sudo systemctl reload caddy
systemctl is-active salmo-cells caddy snpportal
curl -s -w " (salmo-cells, HTTP %{http_code})\n" -H "Host: ${name:-localhost}" http://127.0.0.1:8091/cells/health/
df -h /srv | tail -1
REMOTE
echo "Deployed $COMMIT: https://<a site of the VM>/cells/ (e.g. https://158-39-75-9.sslip.io/cells/)"
