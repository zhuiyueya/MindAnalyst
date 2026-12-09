#!/usr/bin/env bash
# Installed root-owned on the deployment host, invoked via an SSH forced command.
set -euo pipefail
umask 077
cd /opt/mind-analyst
export APP_ENV_FILE=/etc/mind-analyst/app.env
state=/var/lib/mind-analyst-deploy
registry=ghcr.io/zhuiyueya/mindanalyst
preflight() {
  local ok=0
  if ! docker compose version >/dev/null 2>&1 || ! docker info >/dev/null 2>&1; then
    echo "Docker Engine and accessible Compose v2 are required" >&2; ok=1
  fi
  if [[ ! -s $APP_ENV_FILE || ! -r $APP_ENV_FILE ]]; then
    echo "Missing readable production configuration: $APP_ENV_FILE" >&2; ok=1
  fi
  if ! command -v skopeo >/dev/null; then echo "skopeo is required to import release images" >&2; ok=1; fi
  return "$ok"
}
if [[ ${SSH_ORIGINAL_COMMAND:-} == check ]]; then
  preflight
  exit
fi
version_part='(0|[1-9][0-9]*)'
version_pattern="$version_part\.$version_part\.$version_part"
digest='sha256:[0-9a-f]{64}'
if [[ ! ${SSH_ORIGINAL_COMMAND:-} =~ ^deploy[[:space:]]($version_pattern)[[:space:]]([0-9a-f]{40})[[:space:]]($digest)[[:space:]]($digest)[[:space:]]([0-9a-f]{64})$ ]]; then
  echo "Unsupported deployment request" >&2; exit 2
fi
read -r _ version commit api_digest web_digest archive_hash <<< "$SSH_ORIGINAL_COMMAND"
preflight
exec 9>"$state/lock"
flock -n 9 || { echo "Another release is running" >&2; exit 1; }
release="$state/v$version"
if [[ -e $release && $(head -1 "$release") != "$commit" ]]; then
  echo "Version already deployed with another commit" >&2; exit 1
fi
# The runner pulled both GHCR images by immutable digest. Only copy those two
# named entries from the verified archive into this project's local repositories.
archive=$(mktemp "$state/transfer.XXXXXX")
trap 'rm -f -- "$archive"' EXIT
cat > "$archive"
printf '%s  %s\n' "$archive_hash" "$archive" | sha256sum --check --status
export API_IMAGE="$registry-api:sha256-${api_digest#sha256:}"
export WEB_IMAGE="$registry-web:sha256-${web_digest#sha256:}"
for service in api web; do
  image=$API_IMAGE
  if [[ $service == web ]]; then image=$WEB_IMAGE; fi
  if ! docker image inspect "$image" >/dev/null 2>&1; then
    skopeo copy --quiet "docker-archive:$archive:localhost/mindanalyst-$service:release" "docker-archive:/dev/stdout:$image" | docker load
  fi
done
compose=(docker compose -p mindanalyst -f /opt/mind-analyst/compose.yaml)
"${compose[@]}" up -d --no-build --pull never --wait --wait-timeout 240
curl -fsS --retry 5 --retry-all-errors http://127.0.0.1:8080/health/ready >/dev/null
curl -fsS http://127.0.0.1:8080/ >/dev/null
printf '%s\n%s\n%s\n' "$commit" "$API_IMAGE" "$WEB_IMAGE" >"$release.tmp"
mv "$release.tmp" "$release"
ln -sfn "v$version" "$state/current"
echo "Healthy: v$version ($commit)"
