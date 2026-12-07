#!/bin/sh
# Creates local development secrets under deployments/docker/secrets/.
# The directory is git-ignored. Existing files are left untouched.
set -eu
dir="$(dirname "$0")/../deployments/docker/secrets"
mkdir -p "$dir"
chmod 700 "$dir"
for name in database_password sandbox_webhook_secret; do
  file="$dir/$name"
  if [ ! -f "$file" ]; then
    (umask 077; openssl rand -hex 24 > "$file")
    echo "created $file"
  fi
done
