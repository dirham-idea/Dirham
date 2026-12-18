#!/usr/bin/env bash
# Rolling deploy on the VPS (single domain: derham.164-68-103-224.sslip.io).
# Usage: ./scripts/deploy.sh <IMAGE_TAG>
#   - pulls prebuilt GHCR images, restarts the stack, healthchecks the API.
#   - safe to re-run; named volumes (mongo/minio/qdrant/collab_data) persist.
set -euo pipefail
cd "$(dirname "$0")/.."

TAG="${1:?usage: deploy.sh <IMAGE_TAG>}"
export IMAGE_TAG="$TAG"
DOMAIN=derham.164-68-103-224.sslip.io

# One deploy at a time: two overlapping `up -d` runs race on recreating the
# same containers ("container name ... is already in use").
exec 9>/tmp/derham-deploy.lock
flock -w 600 9 || { echo "ERROR: another deploy still holds the lock" >&2; exit 1; }

# The law graph (#23) needs a Neo4j password. The server's .env predates it,
# so create a random one the first time instead of failing or using the dev
# default. Neo4j applies it when its volume is first initialized; keep it.
if ! grep -q '^NEO4J_PASSWORD=.' .env; then
  echo "==> generating NEO4J_PASSWORD in .env (first deploy with the law graph)"
  printf '\nNEO4J_PASSWORD=%s\n' "$(openssl rand -hex 24)" >> .env
fi

# The tag running now, kept after this deploy as the rollback image.
PREV_TAG=$(docker inspect -f '{{.Config.Image}}' derham-backend 2>/dev/null | sed 's/.*://' || true)

echo "==> pulling images for tag $TAG"
# GHCR pulls over this box's IPv6 route sometimes die mid-layer
# ("connection reset by peer"); retry instead of failing the deploy.
for attempt in 1 2 3 4 5; do
  docker compose -f docker-compose.yml -f docker-compose.prod.yml \
    -f docker-compose.deploy.yml --env-file .env pull && break
  if [ "$attempt" -eq 5 ]; then
    echo "ERROR: image pull failed 5 times" >&2
    exit 1
  fi
  echo "pull failed (attempt $attempt), retrying in $((attempt * 5))s"
  sleep $((attempt * 5))
done

echo "==> restarting stack"
docker compose -f docker-compose.yml -f docker-compose.prod.yml \
  -f docker-compose.deploy.yml --env-file .env up -d --remove-orphans

echo "==> waiting for backend to answer"
for _ in $(seq 1 30); do
  if curl -sf -m 5 http://127.0.0.1:8000/openapi.json >/dev/null 2>&1; then
    echo "backend is up"
    break
  fi
  sleep 2
  if [ "$_" -eq 30 ]; then
    echo "ERROR: backend never became healthy" >&2
    docker compose -f docker-compose.yml -f docker-compose.prod.yml \
      -f docker-compose.deploy.yml --env-file .env logs --tail 50 backend
    exit 1
  fi
done

echo "==> frontend check"
curl -sf -m 5 http://127.0.0.1:3001/ >/dev/null \
  && echo "frontend is up" \
  || { echo "ERROR: frontend not answering" >&2; exit 1; }

# Through host Caddy + the real cert, pinned to loopback so it doesn't
# depend on public DNS: catches a broken vhost, proxy or expired cert.
echo "==> public vhost check (https://$DOMAIN via local Caddy)"
for path in / /api/openapi.json; do
  curl -sf -m 10 --resolve "$DOMAIN:443:127.0.0.1" -o /dev/null "https://$DOMAIN$path" \
    || { echo "ERROR: https://$DOMAIN$path not served by Caddy" >&2; exit 1; }
done
echo "vhost is up"

# Every deploy pulls a ~2 GB backend image and none was ever removed: about
# twenty deploys filled the 96 GB disk and the next pull failed mid-layer.
# Keep this tag and the previous one (rollback); only Derham's own images,
# which GHCR still holds, are touched.
echo "==> removing old Derham images (keeping $TAG and ${PREV_TAG:-none})"
docker images --format '{{.Repository}}:{{.Tag}}' \
  | grep '^ghcr.io/dirham-idea/derham-' \
  | while read -r ref; do
      tag=${ref##*:}
      if [ "$tag" != "$TAG" ] && [ "$tag" != "$PREV_TAG" ]; then
        docker rmi "$ref" >/dev/null 2>&1 && echo "removed $ref" || true
      fi
    done

echo "==> deploy $TAG complete"
docker compose -f docker-compose.yml -f docker-compose.prod.yml \
  -f docker-compose.deploy.yml --env-file .env ps
