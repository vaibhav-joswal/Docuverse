#!/bin/sh
set -eu

secret_dir="${DOCUMIND_SECRET_FILES_DIR:-/etc/secrets}"
for setting in DATABASE_URL JWT_SECRET GROQ_API_KEY GEMINI_API_KEY; do
    file="$secret_dir/$setting"
    if [ -e "$file" ] && [ -z "$(printenv "$setting" || true)" ]; then
        if [ ! -r "$file" ]; then
            printf 'Cannot read mounted secret file for %s.\n' "$setting" >&2
            exit 1
        fi
        export "$setting=$(cat "$file")"
    fi
done

alembic upgrade head
exec uvicorn backend.main:app --host 0.0.0.0 --port "${PORT:-8000}"
