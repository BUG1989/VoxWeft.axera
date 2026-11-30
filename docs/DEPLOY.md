# 板端部署

目标形态：VoxWeft runtime、WebUI 和模型服务都运行在同一块 AX8860 上。

```text
Browser
  │ HTTP / WebSocket
  ▼
AX8860 · voxweft.service :3100
  ├── 127.0.0.1:18081 ASR
  ├── 127.0.0.1:18082 MT
  ├── 127.0.0.1:18083 TTS
  └── 127.0.0.1:8080  tempmon
```

## 目录

```text
/opt/voxweft/
  voxweft/          Python package + WebUI
  samples/          参考音色
  voxweft.db        seed DB
  scripts/
  venv/
/etc/voxweft/
  voxweft.env
  tls/
/var/log/voxweft/
/var/lib/voxweft/
```

## 安装

板端需要 Debian ARM64、Python 3.10+、可访问 PyPI 或准备好 wheelhouse。

在板端仓库目录执行：

```bash
sudo SOURCE_DIR="$PWD" deploy/board/install.sh
```

脚本会创建 `voxweft` 系统用户，并把 runtime 安装到 `/opt/voxweft`。

## 配置

```bash
sudoedit /etc/voxweft/voxweft.env
```

常用配置：

```text
VOXWEFT_BACKEND=ax8860
VOXWEFT_HOST=0.0.0.0
VOXWEFT_PORT=3100
AX_ASR_BASE=http://127.0.0.1:18081/v1
AX_MT_BASE=http://127.0.0.1:18082/v1
AX_TTS_BASE=http://127.0.0.1:18083/v1
AX_STATS_URL=http://127.0.0.1:8080/api/stats
VOXWEFT_DB=/opt/voxweft/voxweft.db
```

修改后：

```bash
sudo systemctl restart voxweft
```

## 服务检查

```bash
systemctl status voxweft --no-pager
systemctl restart voxweft
systemctl stop voxweft
systemctl start voxweft
curl -s http://127.0.0.1:3100/health | python3 -m json.tool
```

当前部署验收不要求重启整机。

查看日志：

```bash
journalctl -u voxweft -f
```

## 模型服务

板端 ASR / MT / TTS / Aligner 使用 AXERA 的 llama-server 模型包。运行时只通过
localhost HTTP 调用，不需要把模型权重放进本仓库。

当前板端可能由 `axera-model-manager` 使用 `systemd-run` 启动临时模型单元。产品部署
需要确认：

- 模型服务有持久启动策略，或
- 开机后由 model manager 自动恢复

模型服务全部 ready 后再启动 VoxWeft。HY-MT2 建议使用 `--no-cache-prompt`。

## HTTPS 与麦克风

浏览器只在 `localhost` 或 HTTPS 页面开放麦克风。生产环境必须使用可信证书。

板端没有 Node.js 时，可以直接让 Uvicorn 终止 TLS。生成自签名测试证书：

```bash
sudo bash deploy/board/gen-self-signed-cert.sh <board-ip>
```

然后设置：

```text
VOXWEFT_PORT=3443
VOXWEFT_SSL_CERT=/etc/voxweft/tls/voxweft.crt
VOXWEFT_SSL_KEY=/etc/voxweft/tls/voxweft.key
```

重启服务，访问：

```text
https://<board-ip>:3443/
```

自签名证书需要浏览器手动信任；正式发布建议使用内部 CA 或可信域名证书。

## API Token

设置：

```text
VOXWEFT_API_KEY=replace-with-a-random-token
```

WebSocket 连接需要 token；WebUI 顶部有 `Token（可选）` 输入框。`/health` 和静态页面
仍然用于服务发现和诊断，不包含音频数据。

## 升级与回滚

升级前备份：

```bash
sudo cp /etc/voxweft/voxweft.env /etc/voxweft/voxweft.env.bak
sudo cp -a /opt/voxweft /opt/voxweft.bak-$(date +%Y%m%d-%H%M%S)
```

替换 release、更新 venv 后：

```bash
sudo systemctl restart voxweft
curl -s http://127.0.0.1:3100/health
```

回滚时恢复上一份 `/opt/voxweft` 和 env，再重启服务。
