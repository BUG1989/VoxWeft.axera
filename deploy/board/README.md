# AX8860 board deployment

This directory contains the board-local deployment for the single-board VoxWeft
runtime. The runtime and model services run on the AX8860; no SSH jump host or
PC-side runtime is required.

## Install

Run from a checkout on the board:

```bash
sudo SOURCE_DIR="$PWD" deploy/board/install.sh
```

The installer:

1. installs `libsndfile1` and `python3-venv`;
2. creates the `voxweft` system user;
3. copies the runtime, seed DB and voice samples to `/opt/voxweft`;
4. creates `/opt/voxweft/venv`;
5. installs `/etc/voxweft/voxweft.env`;
6. installs and starts `voxweft.service`.

Edit `/etc/voxweft/voxweft.env` if the model ports differ, then:

```bash
sudo systemctl restart voxweft
curl -s http://127.0.0.1:3100/health | python3 -m json.tool
```

## Service checks

```bash
systemctl status voxweft --no-pager
systemctl restart voxweft
systemctl stop voxweft
systemctl start voxweft
```

No reboot is required for the current deployment check.

## Access

Text mode and file import:

```text
http://<board-ip>:3100/
```

Microphone input requires HTTPS or localhost.

For an internal self-signed test certificate:

```bash
sudo bash gen-self-signed-cert.sh <board-ip>
```

Set `VOXWEFT_PORT=3443`, `VOXWEFT_SSL_CERT` and `VOXWEFT_SSL_KEY` in
`/etc/voxweft/voxweft.env`, then restart the service. Production should use a
trusted certificate from an internal CA or a public domain.

Optional WebSocket authentication:

```text
VOXWEFT_API_KEY=<random token>
```

Enter the same token in the WebUI header before connecting.
