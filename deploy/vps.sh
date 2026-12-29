#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
umask 077
compose=(docker compose --env-file .env.vps -f compose.vps.yaml)

case "${1:-}" in
  init)
    if [[ -e .env.vps ]]; then echo ".env.vps already exists" >&2; exit 1; fi
    set -C
    sed -e "s/^POSTGRES_PASSWORD=$/POSTGRES_PASSWORD=$(openssl rand -hex 32)/" \
        -e "s/^APP_DB_PASSWORD=$/APP_DB_PASSWORD=$(openssl rand -hex 32)/" \
        -e "s/^API_SHARED_SECRET=$/API_SHARED_SECRET=$(openssl rand -hex 32)/" \
        deploy/vps.env.example > .env.vps
    echo "Fill in .env.vps on this host, then run ./deploy/vps.sh check"
    ;;
  ensure-secret)
    # Upgrade an existing deployment without sourcing or rewriting its credentials.
    [[ -f .env.vps ]] || { echo "Run ./deploy/vps.sh init first" >&2; exit 1; }
    chmod 600 .env.vps
    if grep -Eq '^[[:space:]]*(export[[:space:]]+)?API_SHARED_SECRET[[:space:]]*=' .env.vps; then
      echo "API_SHARED_SECRET already present. Left .env.vps unchanged."
    else
      secret=$(openssl rand -hex 32)
      printf '\nAPI_SHARED_SECRET=%s\n' "$secret" >> .env.vps
      echo "Added API_SHARED_SECRET to .env.vps. Copy its value to Vercel Production."
    fi
    ;;
  check|up)
    "${compose[@]}" config --format json | python3 deploy/check.py
    if [[ "$1" == up ]]; then
      "${compose[@]}" build api
      "${compose[@]}" pull db tunnel
      "${compose[@]}" up -d --no-build --pull never --wait --wait-timeout 180
      "${compose[@]}" ps
      echo "Check the tunnel status in Cloudflare and test the public routes."
    fi
    ;;
  status) "${compose[@]}" ps ;;
  backup)
    mkdir -p backups
    file="backups/swadhyay-$(date -u +%Y%m%dT%H%M%SZ).dump"
    set -C
    "${compose[@]}" exec -T db pg_dump -U postgres -Fc swadhyay > "$file.partial"
    "${compose[@]}" exec -T db pg_restore -l < "$file.partial" > /dev/null
    mv "$file.partial" "$file"
    echo "Store an encrypted off-host copy of $file"
    ;;
  *) echo "Usage: ./deploy/vps.sh {init|ensure-secret|check|up|status|backup}" >&2; exit 2 ;;
esac
