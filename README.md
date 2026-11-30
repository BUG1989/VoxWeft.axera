# VoxWeft AXERA

**AX8860 上的实时语音同传工作台。**

[![CI](https://github.com/BUG1989/VoxWeft.axera/actions/workflows/ci.yml/badge.svg)](https://github.com/BUG1989/VoxWeft.axera/actions/workflows/ci.yml)

VoxWeft AXERA 把麦克风或本地音频实时切成语音段，依次完成：

```text
Qwen3-ASR → Hy-MT2 → VoxCPM2
```

浏览器通过 WebSocket 接收转写、译文和流式音频。运行时、WebUI、模型服务都可以
部署在同一块 AX8860 上，不需要云端服务。

![VoxWeft AXERA WebUI](docs/media/axera-webui.png)

[无麦克风演示 GIF](docs/media/axera-demo.gif)

## 背景

这是一个面向 AX8860 / AX8860P 的本地实时同传方案。它复用上游 VoxWeft 的实时切句、
打断、编排和 WebSocket 协议，把模型层替换为 AXERA `llama.cpp` 服务。

目标场景：

- 单机、局域网内的实时会议/演示同传
- 无云端依赖的本地语音翻译
- AX8860 NPU + CPU 的端侧产品验证

当前不是多租户服务：单会话、单用户、每个模型服务一个 slot。

## 当前能力

- 实时 ASR → 翻译 → 流式 TTS
- 单页 WebUI：Pipeline 状态、原文/译文、延迟、电平、板端资源
- 文本模式、按住说话、本地录音文件导入
- 无麦克风演示文本
- VoxCPM2 默认音色 / 参考音色
- WebSocket 自动重连、播放打断、长文本 TTS 分段续跑
- 模型服务健康检查、重试和错误提示
- 板端 OS / CMM / RSS / NPU 温度监控
- 可选 API Token 和 HTTPS

## 架构

产品部署形态：

```text
浏览器
  │ HTTP / WebSocket
  ▼
AX8860 · VoxWeft runtime :3100
  ├── segmenter / orchestrator / router
  ├── WebUI + /health
  ├── Qwen3-ASR     127.0.0.1:18081
  ├── Hy-MT2        127.0.0.1:18082
  ├── VoxCPM2       127.0.0.1:18083
  └── tempmon       127.0.0.1:8080
```

模型服务留在板端 localhost，runtime 只做编排和 WebSocket 服务。

## 板端安装

前提：

- Debian ARM64 / Python 3.10+
- 板端已经能启动 ASR、MT、TTS 三个模型服务
- 板端可以访问 PyPI，或准备好离线 wheel

在板端 checkout 仓库后执行：

```bash
sudo SOURCE_DIR="$PWD" deploy/board/install.sh
```

安装脚本会：

1. 安装 `libsndfile1` 和 `python3-venv`
2. 创建 `/opt/voxweft` 和独立运行用户 `voxweft`
3. 创建 `/opt/voxweft/venv`
4. 写入 `/etc/voxweft/voxweft.env`
5. 安装并启动 `voxweft.service`

修改配置：

```bash
sudoedit /etc/voxweft/voxweft.env
sudo systemctl restart voxweft
```

默认配置：

```text
VOXWEFT_PORT=3100
AX_ASR_BASE=http://127.0.0.1:18081/v1
AX_MT_BASE=http://127.0.0.1:18082/v1
AX_TTS_BASE=http://127.0.0.1:18083/v1
AX_STATS_URL=http://127.0.0.1:8080/api/stats
```

检查：

```bash
systemctl status voxweft --no-pager
curl -s http://127.0.0.1:3100/health | python3 -m json.tool
```

访问：

```text
http://<board-ip>:3100/
```

## 快速上手

### 文本模式

在 WebUI 底部输入文本，点击发送。流程会跳过 ASR：

```text
文本 → Hy-MT2 → VoxCPM2 → 流式播放
```

![连接并完成文本同传](docs/media/axera-quickstart-text.png)

右侧会话控制可以切换语言、音色模式、按住说话、演示文本和本地录音导入：

![会话控制与资源面板](docs/media/axera-quickstart-controls.png)

### 麦克风

浏览器只允许在 `localhost` 或 HTTPS 页面使用麦克风。远程 HTTP 页面可以使用：

- 文本模式
- 演示文本
- 导入本地录音文件
- SSH tunnel：`ssh -L 3100:127.0.0.1:3100 <board-user>@<board-ip>`

产品环境建议在板端配置 HTTPS，见 [`docs/DEPLOY.md`](docs/DEPLOY.md)。

### API Token

如果在 `/etc/voxweft/voxweft.env` 中设置：

```text
VOXWEFT_API_KEY=your-token
```

WebSocket 需要携带 token。WebUI 顶部的 `Token（可选）` 输入框会把它附加到连接 URL。

## 资源占用

AX8860P，2026-11-30，板端 service 版本：

| 项目 | 实测 |
|---|---:|
| VoxWeft runtime cgroup 内存 | 88–90 MB |
| VoxWeft runtime 峰值内存 | 91 MB |
| Runtime 进程 RSS | 约 120 MB |
| 10 轮文本同传 CPU 时间 | 1.14s / 13.27s 墙钟 |
| 平均 CPU | 约 0.09 核，约 8.6% 单核 |
| 10 轮内存变化 | 88.2 → 89.9 MB |
| ASR / MT / TTS / Aligner 模型 RSS | 约 10 GB |
| 板端 OS available | 约 6.2 GB |
| 板端 CMM | 约 14.6 / 49.1 GB |

上表的 runtime 资源不包含模型服务。模型服务是独立常驻进程，实际占用以板端
`tempmon` 和 `systemctl` / `ps` 为准。

## 文档

- [板端部署与 HTTPS](docs/DEPLOY.md)
- [运维、健康检查和监控](docs/OPERATIONS.md)
- [AX8860 backend 细节](docs/AX8860.md)
- [模型说明](docs/MODELS.md)
- [硬件与资源](docs/HARDWARE.md)
- [TTS 实测](docs/TTS-FINDINGS.md)
- [开发记录](docs/DEVLOG.md)

## 相关项目

- [HenryZ838978/VoxWeft](https://github.com/HenryZ838978/VoxWeft)：上游原生 VoxWeft，实时切句、orchestrator、打断和 WebSocket 协议来源
- [AXERA-TECH](https://huggingface.co/AXERA-TECH)：AX8860 Qwen3-ASR / Hy-MT2 / VoxCPM2 模型包
- [OpenBMB/VoxCPM](https://github.com/OpenBMB/VoxCPM)：VoxCPM2 原始模型
- VoxWeft 音色种子和 WebUI 交互语义来自上游项目

模型权重、板端 llama.cpp runtime 和 NPU kernel 不由本仓库分发。

## License

[Apache License 2.0](LICENSE)。第三方归属和模型/权重边界见 [NOTICE](NOTICE)。
