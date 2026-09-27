#!/usr/bin/env bash
# Rolling deploy on the VPS (single domain: derham.serveirc.com).
# Usage: ./scripts/deploy.sh <IMAGE_TAG>
#   - pulls prebuilt GHCR images, restarts the stack, healthchecks the API.
#   - safe to re-run; named volumes (mongo/minio/qdrant/collab_data) persist.
set -euo pipefail
cd "$(dirname "$0")/.."

TAG="${1:?usage: deploy.sh <IMAGE_TAG>}"
export IMAGE_TAG="$TAG"

echo "==> pulling images for tag $TAG"
docker compose -f docker-compose.yml -f docker-compose.prod.yml \
  -f docker-compose.deploy.yml --env-file .env pull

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

echo "==> deploy $TAG complete"
docker compose -f docker-compose.yml -f docker-compose.prod.yml \
  -f docker-compose.deploy.yml --env-file .env ps
