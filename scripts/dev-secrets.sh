#!/bin/sh
# Creates local secrets under deployments/docker/secrets/ (git-ignored).
# Existing files are left untouched.
#
# The directory is private to you (700). Files inside are world-readable (644)
# because Docker Compose mounts them unchanged and the API container runs as a
# non-root user; the directory permission is what protects them on the host.
set -eu
dir="$(cd "$(dirname "$0")/.." && pwd)/deployments/docker/secrets"
mkdir -p "$dir"
chmod 700 "$dir"
for name in database_password sandbox_webhook_secret; do
  file="$dir/$name"
  if [ ! -f "$file" ]; then
    openssl rand -hex 24 > "$file"
    echo "created $file"
  fi
  chmod 644 "$file"
done
