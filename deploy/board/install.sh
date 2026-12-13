#!/usr/bin/env bash
set -euo pipefail

APP_DIR=${APP_DIR:-/opt/voxweft}
CONFIG_DIR=${CONFIG_DIR:-/etc/voxweft}
SOURCE_DIR=${SOURCE_DIR:-$(cd "$(dirname "$0")/../.." && pwd)}
SERVICE_SRC="${SOURCE_DIR}/deploy/board/voxweft.service"
ENV_EXAMPLE="${SOURCE_DIR}/deploy/board/voxweft.env.example"

if [[ ${EUID} -ne 0 ]]; then
  echo "run as root" >&2
  exit 1
fi

DEBIAN_FRONTEND=noninteractive apt-get update
DEBIAN_FRONTEND=noninteractive apt-get install -y libsndfile1 python3-venv

mkdir -p "${APP_DIR}" "${CONFIG_DIR}" /var/lib/voxweft /var/log/voxweft
if ! id voxweft >/dev/null 2>&1; then
  useradd --system --home "${APP_DIR}" --shell /usr/sbin/nologin voxweft
fi
cp -a "${SOURCE_DIR}/voxweft" "${SOURCE_DIR}/samples" \
  "${SOURCE_DIR}/requirements-ax.txt" "${SOURCE_DIR}/pyproject.toml" \
  "${SOURCE_DIR}/scripts" "${APP_DIR}/"
if [[ ! -f "${APP_DIR}/voxweft.db" && -f "${SOURCE_DIR}/voxweft.db" ]]; then
  cp -a "${SOURCE_DIR}/voxweft.db" "${APP_DIR}/voxweft.db"
fi
chown -R voxweft:voxweft "${APP_DIR}" /var/lib/voxweft /var/log/voxweft

if [[ ! -x "${APP_DIR}/venv/bin/python" ]]; then
  python3 -m venv "${APP_DIR}/venv"
  chown -R voxweft:voxweft "${APP_DIR}/venv"
fi
"${APP_DIR}/venv/bin/pip" install --upgrade pip
"${APP_DIR}/venv/bin/pip" install -r "${APP_DIR}/requirements-ax.txt"
chown -R voxweft:voxweft "${APP_DIR}/venv"

if [[ ! -f "${CONFIG_DIR}/voxweft.env" ]]; then
  install -m 600 "${ENV_EXAMPLE}" "${CONFIG_DIR}/voxweft.env"
fi
chown root:voxweft "${CONFIG_DIR}/voxweft.env"
chmod 640 "${CONFIG_DIR}/voxweft.env"
install -m 644 "${SERVICE_SRC}" /etc/systemd/system/voxweft.service

systemctl daemon-reload
systemctl enable --now voxweft.service
systemctl restart voxweft.service
echo "VoxWeft installed in ${APP_DIR}; config: ${CONFIG_DIR}/voxweft.env"
