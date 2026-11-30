#!/usr/bin/env bash
# salmo-cells on salmobase (docs/SALMOBASE.md; G, 2026-11-30: "host the data on salmobase, and also release there a
# docker image there so this can be picked up and deployed on the salmobase server"). Three commands:
#
#   bash cellportal/deploy/salmobase.sh image <version> [folder]
#       The portal's Docker image for the server (linux/amd64), built from the committed code of the tag v<version>
#       (REF=<git ref> for another commit of that version), saved as one file: salmo-cells-<version>.docker.tar.gz and
#       its .sha256, in the folder (default data/docker). The release workflow does the same for each vX.Y.Z tag.
#
#   MODE=dry|run bash cellportal/deploy/salmobase.sh publish [version]
#       From this Mac, to salmobase's datafiles: the data root (data/published, or DATA=<folder>) as
#       datasets/salmo-cells/data/, and, with a version, its image (from the GitHub Release of its tag, or FILE=<a file
#       `image` made>) as datasets/salmo-cells/docker/, with that version's compose.yml (deploy/compose.salmobase.yml)
#       and this script, latest.json and SHA256SUMS. It goes to Orion's copy of the datafiles first, then from Orion
#       (its login nodes reach the server)
#       to the server, readable by all, with catalog.json last so the portal never lists a dataset whose files are
#       still on their way, and the server's copy of the docker folder is checked against SHA256SUMS. Never --delete:
#       earlier versions stay, so a server can go back. MODE=dry (the default) sends nothing and says what would go.
#       Hosts: ORION (default orion, this Mac's ssh name for a login node) and SERVER (default salmobase, Orion's ssh
#       name for the live server; test.salmobase for the test server).
#
#   bash salmobase.sh check <address> [site]
#       One look at a running portal through its pages: the health page, the home page, a dataset's explorer, a static
#       file and that dataset's cells.zarr where the browser fetches it. <address> is without /cells/; [site] is the
#       name the site answers to, when the address is not it (e.g. http://127.0.0.1 salmobase.org on the server).
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
root=$(cd "$here/../.." && pwd)
DEST=datasets/salmo-cells
ORION=${ORION:-orion} SERVER=${SERVER:-salmobase}
SHARE=${SHARE:-/mnt/project/ELIXIR/salmobase/datafiles}  # Orion's copy of salmobase's datafiles

sha256() { if command -v sha256sum >/dev/null; then sha256sum "$@"; else shasum -a 256 "$@"; fi; }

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
  local v=${1:-} mode=${MODE:-dry} data=${DATA:-$root/data/published} name n
  case $mode in dry|run) ;; *) echo "MODE is dry or run" >&2; exit 1 ;; esac
  local rs=(rsync -rt --itemize-changes --stats)
  [ "$mode" = run ] || rs+=(--dry-run)
  [ -f "$data/catalog.json" ] || { echo "no data root at $data (celldata publish makes one)" >&2; exit 1; }
  stage=$(mktemp -d)  # global: the trap runs after this function
  trap 'rm -rf "$stage"' EXIT
  if [ -n "$v" ]; then  # the docker folder: the image, how to run it, and how to check it
    name=salmo-cells-$v.docker.tar.gz
    mkdir "$stage/docker"
    if [ -n "${FILE:-}" ]; then  # a file `image` made, for a version without a tag
      [ "$(basename "$FILE")" = "$name" ] || { echo "FILE is not $name" >&2; exit 1; }
      cp "$FILE" "$FILE.sha256" "$stage/docker/"
    else  # the image the release workflow built from the tag
      gh release download "v$v" --repo garethgillard/salmo-cells --dir "$stage/docker" --pattern "$name*" ||
        { echo "no image in a GitHub Release v$v: tag v$v (the release workflow builds it), or give FILE=" >&2; exit 1; }
    fi
    (cd "$stage/docker" && sha256 -c --quiet "$name.sha256") || { echo "$name does not match its sha256: not published" >&2; exit 1; }
    from() {  # <file in deploy/>: the tag's (or REF's), else this checkout's
      git -C "$root" show "${REF:-v$v}:cellportal/deploy/$1" 2>/dev/null || cat "$here/$1"
    }
    from compose.salmobase.yml > "$stage/docker/compose.yml"
    from salmobase.sh > "$stage/docker/salmobase.sh"
    printf '{"version": "%s", "file": "%s", "sha256": "%s"}\n' "$v" "$name" "$(cut -d' ' -f1 "$stage/docker/$name.sha256")" \
      > "$stage/docker/latest.json"
    (cd "$stage/docker" && sha256 "$name" compose.yml salmobase.sh > SHA256SUMS)
  fi
  n=$(find "$data" -type f | wc -l | tr -d ' ')
  echo "data root $data: $n files, $(du -sh "$data" | cut -f1); ${v:+image $v; }$mode"

  echo "1. this Mac -> $ORION:$SHARE/$DEST/"
  if ssh -o BatchMode=yes "$ORION" "test -d '$SHARE/$DEST'"; then :
  elif [ "$mode" = run ]; then ssh -o BatchMode=yes "$ORION" "mkdir -p '$SHARE/$DEST'"
  else echo "   $SHARE/$DEST is not there yet: everything would go"; fi
  if ssh -o BatchMode=yes "$ORION" "test -d '$SHARE/$DEST'"; then
    "${rs[@]}" --exclude /catalog.json "$data/" "$ORION:$SHARE/$DEST/data/" | tail -n 5
    "${rs[@]}" "$data/catalog.json" "$ORION:$SHARE/$DEST/data/catalog.json" | grep '^[<>c]' || true
    [ -z "$v" ] || "${rs[@]}" "$stage/docker/" "$ORION:$SHARE/$DEST/docker/" | grep '^[<>c]' || true
  fi

  echo "2. $ORION -> $SERVER:datafiles/$DEST/ (from Orion's copy as it is now)"
  ssh -o BatchMode=yes "$ORION" "bash -s" -- "$SHARE/$DEST" "$SERVER" "$DEST" "$mode" <<'ORION'
set -euo pipefail
share=$1 server=$2 dest=$3 mode=$4
[ -d "$share/data" ] || { echo "   nothing on Orion yet"; exit 0; }
rs=(rsync -rt --mkpath --chmod=D755,F644 --itemize-changes --stats)
[ "$mode" = run ] || rs+=(--dry-run)
"${rs[@]}" --exclude /catalog.json "$share/data/" "$server:datafiles/$dest/data/" | tail -n 5
"${rs[@]}" "$share/data/catalog.json" "$server:datafiles/$dest/data/catalog.json" | grep '^[<>c]' || true
[ -d "$share/docker" ] && "${rs[@]}" "$share/docker/" "$server:datafiles/$dest/docker/" | grep '^[<>c]' || true
if [ "$mode" = run ] && [ -d "$share/docker" ]; then
  ssh -o BatchMode=yes "$server" "cd datafiles/$dest/docker && sha256sum -c --quiet SHA256SUMS" &&
    echo "   on $server: the docker folder matches SHA256SUMS"
fi
ORION
  [ "$mode" = run ] && echo "published: https://salmobase.org/datafiles/$DEST/" || echo "dry run: nothing was sent (MODE=run sends it)"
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
