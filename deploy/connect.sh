#!/usr/bin/env bash
set -euo pipefail
umask 077
dir=$(mktemp -d)
trap 'rm -rf -- "$dir"' EXIT
printf '%s\n' "${DEPLOY_KEY:?}" >"$dir/key"
printf '%s\n' "${DEPLOY_KNOWN_HOSTS:?}" >"$dir/hosts"
ssh -T -o BatchMode=yes -o ConnectTimeout=12 -o IdentitiesOnly=yes \
  -o StrictHostKeyChecking=yes -o UserKnownHostsFile="$dir/hosts" \
  -i "$dir/key" "mind-deploy@${DEPLOY_HOST:?}" "$@"
