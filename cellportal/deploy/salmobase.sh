#!/usr/bin/env bash
# salmo-cells on salmobase (docs/SALMOBASE.md). G, 2026-11-30: "Serve the datafiles on salmobase, but have a docker
# image as a github release, the same way as salmo-snp does it." Three commands:
#
#   bash cellportal/deploy/salmobase.sh image <version> [folder]
#       The portal's Docker image for the server (linux/amd64), built from the committed code of the tag v<version>
#       (REF=<git ref> for another commit of that version), saved as one file: salmo-cells-<version>.docker.tar.gz and
#       its .sha256, in the folder (default data/docker). The release workflow does the same for each vX.Y.Z tag and
#       attaches them to the tag's GitHub Release, with compose.salmobase.yml and this script.
#
#   MODE=dry|run bash cellportal/deploy/salmobase.sh publish
#       From this Mac, the data root (data/published, or DATA=<folder>) to salmobase's datafiles, as
#       datasets/salmo-cells/data/: to Orion's copy of the datafiles first, then from Orion (its login nodes reach the
#       server) to the server, readable by all, with catalog.json last so the portal never lists a dataset whose files
#       are still on their way; then it checks that catalog.json answers on the web. Never --delete: earlier versions of
#       a dataset stay. MODE=dry (the default) sends nothing and says what would go. Hosts: ORION (default orion, this
#       Mac's ssh name for a login node), SERVER (default salmobase, Orion's ssh name for the live server;
#       test.salmobase for the test server) and SITE (the server's name on the web, default <SERVER>.org).
#
#   bash salmobase.sh check <address> [site]
#       One look at a running portal through its pages: the health page, the home page, a dataset's explorer, a static
#       file and that dataset's cells.zarr where the browser fetches it. <address> is without /cells/; [site] is the
#       name the site answers to, when the address is not it (e.g. http://127.0.0.1 salmobase.org on the server).
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
root=$(cd "$here/../.." && pwd)
DEST=datasets/salmo-cells/data
ORION=${ORION:-orion} SERVER=${SERVER:-salmobase}
SHARE=${SHARE:-/mnt/project/ELIXIR/salmobase/datafiles}  # Orion's copy of salmobase's datafiles

sha256() { if command -v sha256sum >/dev/null; then sha256sum "$@"; else shasum -a 256 "$@"; fi; }
# <command...> again until it succeeds, at most six times: Orion's login nodes cut a long rsync after some minutes
# (2026-11-30: after 5 to 9), and rsync goes on from where it stopped
again() { local i; for i in 1 2 3 4 5 6; do "$@" && return 0; echo "   cut, going on ($i)" >&2; sleep 10; done; return 1; }

image() {
  local v=${1:?usage: salmobase.sh image <version> [folder]} out=${2:-$root/data/docker}
  local ref=${REF:-v$v} name=salmo-cells-$v.docker.tar.gz have
  git -C "$root" rev-parse -q --verify "$ref^{commit}" >/dev/null || { echo "no $ref here: tag it, or give REF=<git ref>" >&2; exit 1; }
  have=$(git -C "$root" show "$ref:cellportal/pyproject.toml" | sed -n 's/^version = "\(.*\)"/\1/p')
  [ "$have" = "$v" ] || { echo "$ref is salmo-cells $have, not $v" >&2; exit 1; }
  mkdir -p "$out"
  # the committed code only (git archive), so the image is the tag's whatever else is in this checkout
  git -C "$root" archive --format=tar "$ref" cellportal |
    docker build --platform "${PLATFORM:-linux/amd64}" -f cellportal/deploy/Dockerfile -t "salmo-cells:$v" \
      --label "org.opencontainers.image.version=$v" --label "org.opencontainers.image.revision=$(git -C "$root" rev-parse "$ref")" \
      --label "org.opencontainers.image.source=https://github.com/garethgillard/salmo-cells" -
  docker save "salmo-cells:$v" | gzip -6 > "$out/$name.part"
  mv "$out/$name.part" "$out/$name"
  (cd "$out" && sha256 "$name" > "$name.sha256")
  echo "$out/$name: $(du -h "$out/$name" | cut -f1), sha256 $(cut -c1-12 "$out/$name.sha256")"
}

publish() {
  local mode=${MODE:-dry} data=${DATA:-$root/data/published} url
  case $mode in dry|run) ;; *) echo "MODE is dry or run" >&2; exit 1 ;; esac
  [ $# -eq 0 ] || { echo "publish sends the data root only: the image is a GitHub Release (docs/SALMOBASE.md)" >&2; exit 1; }
  [ -f "$data/catalog.json" ] || { echo "no data root at $data (celldata publish makes one)" >&2; exit 1; }
  local rs=(rsync -rt --exclude .DS_Store --itemize-changes --stats)
  [ "$mode" = run ] || rs+=(--dry-run)
  echo "data root $data: $(find "$data" -type f ! -name .DS_Store | wc -l | tr -d ' ') files, $(du -sh "$data" | cut -f1); $mode"

  echo "1. this Mac -> $ORION:$SHARE/$DEST/"
  if ssh -n -o BatchMode=yes "$ORION" "test -d '$SHARE/$DEST'"; then :
  elif [ "$mode" = run ]; then ssh -n -o BatchMode=yes "$ORION" "mkdir -p '$SHARE/$DEST'"
  else echo "   $SHARE/$DEST is not there yet: everything would go"; fi
  if ssh -n -o BatchMode=yes "$ORION" "test -d '$SHARE/$DEST'"; then
    again "${rs[@]}" --exclude /catalog.json "$data/" "$ORION:$SHARE/$DEST/" | tail -n 5
    again "${rs[@]}" "$data/catalog.json" "$ORION:$SHARE/$DEST/catalog.json" | { grep '^[<>c]' || true; }
    # a cut rsync can leave its temporary file behind (.<name>.XXXXXX, here 0 bytes on 2026-11-30): not data
    [ "$mode" = dry ] || ssh -n -o BatchMode=yes "$ORION" "find '$SHARE/$DEST' -type f -name '.*.??????' -print -delete"
  fi

  echo "2. $ORION -> $SERVER:datafiles/$DEST/ (from Orion's copy as it is now)"
  ssh -o BatchMode=yes "$ORION" "bash -s" -- "$SHARE/$DEST" "$SERVER" "$DEST" "$mode" <<'ORION'
set -euo pipefail
from=$1 server=$2 dest=$3 mode=$4
again() { local i; for i in 1 2 3 4 5 6; do "$@" && return 0; echo "   cut, going on ($i)" >&2; sleep 10; done; return 1; }
[ -d "$from" ] || { echo "   nothing on Orion yet"; exit 0; }
# The server's datafiles is a link (to /data/datafiles), and rsync makes no folder through a link (--mkpath fails with
# "Too many levels of symbolic links"): mkdir makes it. ssh -n: an ssh here would otherwise read the rest of this
# script, which comes on stdin (on 2026-11-30 the mkdir did, and nothing after it ran).
if [ "$mode" = run ]; then
  ssh -n -o BatchMode=yes "$server" "mkdir -p datafiles/$dest"
elif ! ssh -n -o BatchMode=yes "$server" "test -d datafiles/$dest"; then
  echo "   datafiles/$dest is not on $server yet: everything would go"
  exit 0
fi
# Readable by all: -p sets every folder and file to 755 and 644, also those a cut run left behind (rsync opens a
# folder up only once it has filled it: 14 stayed 700 after a cut on 2026-11-30, and Apache answered 403 below them).
# No temporary file of a cut rsync goes to the server.
rs=(rsync -rtp --chmod=D755,F644 --exclude .DS_Store --exclude '.*.??????' --itemize-changes --stats)
[ "$mode" = run ] || rs+=(--dry-run)
again "${rs[@]}" --exclude /catalog.json "$from/" "$server:datafiles/$dest/" | tail -n 5
again "${rs[@]}" "$from/catalog.json" "$server:datafiles/$dest/catalog.json" | { grep '^[<>c]' || true; }
[ "$mode" = dry ] || ssh -n -o BatchMode=yes "$server" "find datafiles/$dest -type f -name '.*.??????' -print -delete"
echo "   $server: done"
ORION
  if [ "$mode" = dry ]; then echo "dry run: nothing was sent (MODE=run sends it)"; return; fi
  url=https://${SITE:-$SERVER.org}/datafiles/$DEST/catalog.json  # where the world gets it
  [ "$(curl -fsS "$url" | sha256 | cut -c1-64)" = "$(sha256 < "$data/catalog.json" | cut -c1-64)" ] ||
    { echo "$url is not this data root's catalog.json: not published" >&2; exit 1; }
  echo "published: ${url%catalog.json}"
}

check() {
  local base=${1:?usage: salmobase.sh check <address> [site]} host=${2:-} body code explore store failed=0
  base=${base%/}
  get() {  # <path or URL>: the body in $body, the status in $code
    local url=$1 site=()
    case $url in http://*|https://*) ;; *) url=$base$url ;; esac
    [ -z "$host" ] || site=(-H "Host: $host" -H "X-Forwarded-Proto: https")
    body=$(curl -sS --max-time 60 ${site[@]+"${site[@]}"} -w '\n%{http_code}' "$url") || body=$'\n000'
    code=${body##*$'\n'} body=${body%$'\n'*}
  }
  say() {  # <what> <path>: one line, and a failure unless 200
    if [ "$code" = 200 ]; then echo "$1: ok ($2)"; else echo "$1: FAILED, HTTP $code ($2)"; failed=1; fi
  }
  get /cells/health/
  echo "health: HTTP $code: $(printf '%s' "$body" | head -1)"
  [ "$code" = 200 ] || failed=1
  get /cells/
  say "home page" /cells/
  explore=$(printf '%s' "$body" | grep -o 'href="/cells/explore/[^"?]*' | head -1 | sed 's/^href="//') || true
  [ -n "$explore" ] || { echo "home page: no dataset to explore"; exit 1; }
  get "$explore"
  say explorer "$explore"
  store=$(printf '%s' "$body" | grep -o '"store": "[^"]*"' | head -1 | sed 's/^"store": "//; s/"$//') || true
  get /cells/static/cellportal/style.css
  say "static files" /cells/static/cellportal/style.css
  if [ -n "$store" ]; then
    get "$store.zmetadata"
    say "its data, where the browser fetches it" "$store.zmetadata"
  else
    echo "explorer: no cells.zarr named in its page"; failed=1
  fi
  [ "$failed" = 0 ] && echo "check: ok" || { echo "check: FAILED"; exit 1; }
}

cmd=${1:-}
shift || true
case $cmd in
  image|publish|check) "$cmd" "$@" ;;
  *) awk 'NR > 1 && !/^#/ {exit} NR > 1 {sub(/^# ?/, ""); print}' "$0"; exit 1 ;;
esac
