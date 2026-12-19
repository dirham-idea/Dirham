#!/usr/bin/env bash
# One-shot local bring-up: checks prerequisites, starts the stack, waits for
# the API, seeds policies, runs doctor. Safe to re-run.
set -uo pipefail
cd "$(dirname "$0")/.."
ok()  { printf "  \033[32m✓\033[0m %s\n" "$1"; }
bad() { printf "  \033[31m✗\033[0m %s\n" "$1"; }

echo "== Prerequisites"
docker info >/dev/null 2>&1 && ok "Docker is running" || { bad "Docker isn't running — start Docker Desktop and re-run"; exit 1; }
[ -f .env ] && ok ".env present" || { bad ".env missing"; exit 1; }
if curl -fsS http://localhost:11434/api/tags 2>/dev/null | grep -q nomic-embed-text; then
  ok "Ollama up with nomic-embed-text"
else
  bad "Ollama not reachable or nomic-embed-text not pulled — run: ollama serve & ollama pull nomic-embed-text"; exit 1
fi

echo "== Starting stack (first run builds images: a few minutes)"
docker compose -f docker-compose.yml up -d --build || { bad "docker compose up failed"; exit 1; }

echo "== Waiting for the API (backend runs 'uv sync' on first boot)"
for i in $(seq 1 120); do
  code=$(curl -s -o /dev/null -w '%{http_code}' http://localhost:8000/docs || true)
  [ "$code" = "200" ] && { ok "API up at http://localhost:8000"; break; }
  [ "$i" = 120 ] && { bad "API not up after 6 min — showing backend logs"; docker compose logs --tail=60 backend; exit 1; }
  sleep 3
done

echo "== Waiting for the frontend"
for i in $(seq 1 100); do
  code=$(curl -s -o /dev/null -w '%{http_code}' http://localhost:3001 || true)
  [ "$code" = "200" ] && { ok "Web up at http://localhost:3001"; break; }
  [ "$i" = 100 ] && { bad "frontend not up after 5 min — showing logs"; docker compose logs --tail=60 frontend; exit 1; }
  sleep 3
done

echo "== Seeding starter policies"
docker compose -f docker-compose.yml exec -T backend uv run python scripts/seed_policies.py && ok "policies seeded" || bad "seed failed (see output above)"

echo "== Doctor"
./scripts/doctor.sh || true
echo
echo "Done → web http://localhost:3001 · api http://localhost:8000/docs · LLM status http://localhost:8000/health/llm"
