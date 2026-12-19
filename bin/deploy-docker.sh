#!/usr/bin/env bash
# deploy-docker.sh — build this fork's local SearXNG image and deploy it to Docker.
#
# ./manage container.build docker builds localhost/searxng/searxng:latest from this checkout.
# container/docker-compose.override.yml selects that image and bind-mounts the fork's files.
# Recreate the container so the new image and mounts take effect; a bare `docker compose up -d`
# can leave the old container running. PYTHONPYCACHEPREFIX prevents stale image bytecode.
#
#   bin/deploy-docker.sh             print the plan: build, compose files, image, running set
#   bin/deploy-docker.sh --apply     build the local image and recreate the container
#
# NO FLAG IS THE DRY RUN, like the sibling deploy-skills.sh. There is no --check: Docker
# reports its own state (`docker compose ps`) and there is no file tree to diff.
#
# Exit: 0 dry run printed or deployed, 1 a build or docker failure, 2 usage.
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO="$(dirname "$HERE")"
COMPOSE_DIR="$REPO/container"
COMPOSE_FILE="$COMPOSE_DIR/docker-compose.yml"
# THE OVERRIDE IS NAMED EXPLICITLY. With --file, Compose does not auto-load
# docker-compose.override.yml; omitting it would lose the local image, mounts, env,
# and PYTHONPYCACHEPREFIX.
COMPOSE_OVERRIDE="$COMPOSE_DIR/docker-compose.override.yml"
SERVICE=core
PROJECT=searxng
APPLY=0

usage() {
cat <<'USAGE'
bin/deploy-docker.sh [--apply]

  (no flag)   the dry run: the compose files, local image, container set, nothing done
  --apply     build localhost/searxng/searxng:latest and recreate the container from it
  -h, --help  this text

Compose project: searxng, from container/docker-compose.yml plus the override it loads
automatically. Env: container/.env (committed) and container/.env.prod (gitignored).

Run it after any change under searx/ or container/, or any change to the Compose environment.
The apply builds the image from this checkout before recreating the container.

Exit: 0 dry run printed or deployed, 1 a build or docker failure, 2 usage.
USAGE
}

while [ $# -gt 0 ]; do
  case "$1" in
    --apply) APPLY=1; shift ;;
    --dry-run) shift ;;
    -h|--help) usage; exit 0 ;;
    *) echo "deploy-docker.sh: unknown arg: $1" >&2; usage >&2; exit 2 ;;
  esac
done

command -v docker >/dev/null 2>&1 || { echo "deploy-docker.sh: no 'docker' on PATH" >&2; exit 2; }
[ -f "$COMPOSE_FILE" ] || { echo "deploy-docker.sh: no $COMPOSE_FILE" >&2; exit 1; }
[ -f "$COMPOSE_DIR/.env" ] || { echo "deploy-docker.sh: no $COMPOSE_DIR/.env" >&2; exit 1; }

compose() { docker compose --project-name "$PROJECT" \
  --file "$COMPOSE_FILE" --file "$COMPOSE_OVERRIDE" "$@"; }

# The config must parse before anything is printed as a plan: a refused manifest looks
# exactly like a plan followed by a deploy that recreated nothing.
if ! config="$(compose config 2>&1)"; then
  echo "deploy-docker.sh: container/docker-compose.yml does not resolve:" >&2
  printf '%s\n' "$config" >&2
  exit 1
fi
echo "deploy plan"
echo "  repo     $REPO"
echo "  compose  $COMPOSE_FILE (+ container/docker-compose.override.yml)"
echo "  project  $PROJECT"
echo "  image    localhost/searxng/searxng:latest"
echo "  build    ./manage container.build docker"
echo "  command  docker compose up -d --force-recreate --remove-orphans --pull never $SERVICE"
echo ""
echo "now running"
docker ps --filter "label=com.docker.compose.project=$PROJECT" \
          --format '  {{.Label "com.docker.compose.service"}}\t{{.Image}}\t{{.Status}}' 2>/dev/null || true

if [ "$APPLY" = 0 ]; then
  echo ""
  echo "dry run — nothing built or recreated. Re-run with --apply."
  exit 0
fi

echo ""
echo "building localhost/searxng/searxng:latest"
(
  cd "$REPO"
  ./manage container.build docker
) || { echo "deploy-docker.sh: build failed" >&2; exit 1; }

echo ""
echo "redeploying"
compose up -d --force-recreate --remove-orphans --pull never "$SERVICE" \
  || { echo "deploy-docker.sh: up failed" >&2; exit 1; }

echo ""
echo "deployed:"
compose ps
echo ""
host="$(sed -n 's/^SEARXNG_HOST=//p' "$COMPOSE_DIR/.env" | tail -1)"
port="$(sed -n 's/^SEARXNG_PORT=//p' "$COMPOSE_DIR/.env" | tail -1)"
echo "check: curl -s -o /dev/null -w '%{http_code}\\n' http://${host:-127.0.0.1}:${port:-8080}/healthz"
