#!/usr/bin/env bash
set -euo pipefail

HOST=${1:-$(hostname -I | awk '{print $1}')}
TLS_DIR=${TLS_DIR:-/etc/voxweft/tls}

mkdir -p "${TLS_DIR}"
chmod 700 "${TLS_DIR}"

openssl req -x509 -newkey rsa:2048 -sha256 -nodes -days 3650 \
  -subj "/CN=${HOST}" \
  -addext "subjectAltName=IP:${HOST},IP:127.0.0.1,DNS:localhost" \
  -keyout "${TLS_DIR}/voxweft.key" \
  -out "${TLS_DIR}/voxweft.crt"

if getent group voxweft >/dev/null 2>&1; then
  chown root:voxweft "${TLS_DIR}" "${TLS_DIR}/voxweft.key" "${TLS_DIR}/voxweft.crt"
  chmod 750 "${TLS_DIR}"
  chmod 640 "${TLS_DIR}/voxweft.key"
  chmod 644 "${TLS_DIR}/voxweft.crt"
else
  chmod 600 "${TLS_DIR}/voxweft.key"
  chmod 644 "${TLS_DIR}/voxweft.crt"
fi
echo "certificate: ${TLS_DIR}/voxweft.crt"
echo "key:         ${TLS_DIR}/voxweft.key"
echo "Add VOXWEFT_SSL_CERT / VOXWEFT_SSL_KEY to /etc/voxweft/voxweft.env, then restart voxweft."
