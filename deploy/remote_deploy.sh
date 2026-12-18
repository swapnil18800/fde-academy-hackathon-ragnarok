#!/usr/bin/env bash
# Runs ON the EC2 instance, as root, from /srv/app (the workflow has already pulled main).
# Builds the image, reads runtime settings from Parameter Store, and swaps the container.
# It prints setting NAMES only, never values.
set -euo pipefail

REGION="${AWS_REGION:-ap-south-1}"
PREFIX="/ragnarok/"
ENV_FILE="/srv/ragnarok.env"
SITE_HOST="$(cat /srv/site_host 2>/dev/null || echo ':80')"

cd /srv/app
echo "deploying $(git rev-parse --short HEAD) for host ${SITE_HOST}"

# 1. Build first, so a broken build leaves the running container untouched.
docker build -q -t ragnarok-app:new .

# 2. Runtime settings: every parameter under /ragnarok/ becomes NAME=value.
umask 077
aws ssm get-parameters-by-path --region "$REGION" --path "$PREFIX" --recursive --with-decryption \
  --query 'Parameters[].[Name,Value]' --output text \
  | while IFS=$'\t' read -r name value; do printf '%s=%s\n' "${name##*/}" "$value"; done > "$ENV_FILE.tmp"
mv "$ENV_FILE.tmp" "$ENV_FILE"
echo "settings loaded: $(cut -d= -f1 "$ENV_FILE" | tr '\n' ' ')"

# 3. Swap the app container.
docker network inspect ragnarok >/dev/null 2>&1 || docker network create ragnarok >/dev/null
docker tag ragnarok-app:new ragnarok-app:live
docker rm -f app >/dev/null 2>&1 || true
docker run -d --name app --network ragnarok --restart unless-stopped \
  --env-file "$ENV_FILE" -e PORT=8000 -e CACHE_DIR=/cache -v /srv/ragnarok-cache:/cache ragnarok-app:live >/dev/null

# 4. Caddy in front: HTTPS when SITE_HOST is a host name, plain HTTP when it is ":80".
if [ "$(docker inspect -f '{{.State.Running}}' caddy 2>/dev/null || echo false)" != "true" ] \
   || [ "$(docker inspect -f '{{range .Config.Env}}{{println .}}{{end}}' caddy | grep '^SITE_HOST=' | cut -d= -f2-)" != "$SITE_HOST" ]; then
  docker rm -f caddy >/dev/null 2>&1 || true
  docker run -d --name caddy --network ragnarok --restart unless-stopped \
    -p 80:80 -p 443:443 -e SITE_HOST="$SITE_HOST" \
    -v /srv/app/deploy/Caddyfile:/etc/caddy/Caddyfile:ro -v caddy_data:/data -v caddy_config:/config \
    caddy:2 >/dev/null
else
  docker exec caddy caddy reload --config /etc/caddy/Caddyfile >/dev/null 2>&1 || true
fi

# 5. Wait until the app answers, then clean up old images.
for i in $(seq 1 90); do
  if docker exec caddy wget -q -O /dev/null http://app:8000/docs 2>/dev/null; then
    echo "app is answering"; docker image prune -f >/dev/null; exit 0
  fi
  sleep 2
done
echo "app did not answer in time; last log lines:"; docker logs --tail 40 app 2>&1
exit 1
