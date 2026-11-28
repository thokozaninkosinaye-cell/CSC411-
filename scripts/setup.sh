#!/bin/sh
# One-time setup for docker compose: a self-signed TLS certificate and a .env file of random secrets.
set -eu
cd "$(dirname "$0")/.."
mkdir -p certs
if [ ! -f certs/cert.pem ]; then
  openssl req -x509 -newkey rsa:2048 -nodes -days 365 -keyout certs/key.pem -out certs/cert.pem \
    -subj "/CN=legal-status-checker" \
    -addext "subjectAltName=DNS:gateway,DNS:home-affairs,DNS:police,DNS:commerce,DNS:localhost,IP:127.0.0.1" 2>/dev/null
  # development only: the unprivileged container user must be able to read the key from the bind mount
  chmod 644 certs/cert.pem certs/key.pem
  echo "Created certs/cert.pem (self-signed, valid 365 days)"
fi
if [ ! -f .env ]; then
  {
    echo "HOME_AFFAIRS_SERVICE_KEY=$(openssl rand -hex 24)"
    echo "POLICE_SERVICE_KEY=$(openssl rand -hex 24)"
    echo "COMMERCE_SERVICE_KEY=$(openssl rand -hex 24)"
    echo "JWT_SECRET=$(openssl rand -hex 32)"
    echo "KEY_IMMIGRATION=$(openssl rand -hex 16)"
    echo "KEY_POLICE=$(openssl rand -hex 16)"
    echo "KEY_LABOUR=$(openssl rand -hex 16)"
    echo "KEY_ADMIN=$(openssl rand -hex 16)"
  } > .env
  chmod 600 .env
  echo "Created .env with random secrets. The officer API keys (KEY_*) are in that file;"
  echo "paste one into the web client's API key box to sign in."
fi
echo "Next: docker compose up --build   ->   https://localhost:5000 (accept the self-signed certificate)"
