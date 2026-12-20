#!/usr/bin/env bash
set -euo pipefail

main() {
    revision=${1:?Expected a Git commit SHA}
    [[ "$revision" =~ ^[0-9a-f]{40}$ ]]
    cd /root/Aurum

    exec 9>/root/aurum-deploy.lock
    flock -w 60 9

    if [[ $(git branch --show-current) != main ]] ||
       [[ -n $(git status --porcelain --untracked-files=no) ]]; then
        echo "Production checkout must be on main with no tracked changes." >&2
        exit 1
    fi

    git fetch origin refs/heads/main
    git merge-base --is-ancestor "$revision" FETCH_HEAD
    if [[ $(git rev-parse HEAD) != "$revision" ]] &&
       git merge-base --is-ancestor "$revision" HEAD; then
        echo "Skipping an older revision."
        exit 0
    fi
    git merge-base --is-ancestor HEAD "$revision"

    compose=(docker compose -f docker-compose.yml -f docker-compose.tls.yml)
    umask 077
    backup_dir=/root/aurum-backups
    mkdir -p -m 700 "$backup_dir"
    backup=$(mktemp "$backup_dir/$(date -u +%Y%m%dT%H%M%SZ)-${revision:0:12}.XXXXXX")
    trap 'rm -f -- "$backup"' EXIT

    # Use the running database container's settings and local socket.
    "${compose[@]}" exec -T db sh -ec 'pg_dump -Fc -U "$POSTGRES_USER" -d "$POSTGRES_DB"' > "$backup"
    "${compose[@]}" exec -T db pg_restore --file=/dev/null < "$backup"
    mv -- "$backup" "$backup.dump"
    trap - EXIT
    echo "Database backup saved to $backup.dump"

    # Git checkout modes propagate into Docker COPY layers.
    umask 022
    git merge --ff-only --no-overwrite-ignore "$revision"
    "${compose[@]}" build backend web
    # Keep the existing database container and its volume in place.
    # Recreate nginx so it resolves the new backend container address.
    "${compose[@]}" up -d --no-deps --no-build --force-recreate backend web
    # Rebind the Caddyfile if Git replaced it while updating the checkout.
    "${compose[@]}" up -d --no-deps --force-recreate caddy

    domain=$("${compose[@]}" exec -T caddy printenv AURUM_DOMAIN)
    for attempt in {1..60}; do
        if status=$(curl --silent --max-time 3 --noproxy '*' \
            --resolve "$domain:443:127.0.0.1" --output /dev/null --write-out '%{http_code}' \
            "https://$domain/api/health") && [[ "$status" == 200 ]]; then
            echo "Deployed $revision"
            exit 0
        fi
        sleep 2
    done

    "${compose[@]}" ps
    echo "The HTTPS API did not become healthy after deploying $revision." >&2
    exit 1
}

# Compose commands must not consume the script streamed over SSH.
main "$@" </dev/null
