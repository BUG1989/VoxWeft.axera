# 运维与监控

## 健康检查

```bash
curl -s http://127.0.0.1:3100/health | python3 -m json.tool
```

重点看：

- `status`: 运行时状态
- `ax8860.asr.ok`
- `ax8860.translation.ok`
- `ax8860.tts.ok`
- `ax8860.resources`: OS / CMM / RSS / NPU 温度

## 常见状态

### 模型离线

检查模型端口：

```bash
for p in 18081 18082 18083 18084; do
  curl -s -o /dev/null -w "$p %{http_code}\n" http://127.0.0.1:$p/v1/models
done
```

全部 200 后重启 `voxweft`。

### Token 认证失败

确认：

```text
/etc/voxweft/voxweft.env 中的 VOXWEFT_API_KEY
WebUI 顶部 Token 输入框
WebSocket URL 中包含 token
```

### 麦克风不可用

检查页面协议：

```text
https://...   可用
http://localhost  可用
http://局域网IP   浏览器禁用麦克风
```

远程 HTTP 只能使用文本、演示或录音导入。

## 资源监控

板端 `tempmon` 已经在 8080 提供资源快照。也可以使用仓库脚本采样并生成 Markdown：

```bash
AX_STATS_URL=http://127.0.0.1:8080/api/stats \
  /opt/voxweft/venv/bin/python scripts/monitor_ax_resources.py \
  --output /tmp/ax-resources.csv --interval 2

/opt/voxweft/venv/bin/python scripts/ax_resource_report.py \
  /tmp/ax-resources.csv --markdown
```

报告会给出首尾漂移、最小值/最大值、llama 进程数和温度。

## 长稳运行建议

- 用预热后的长时间趋势判断内存问题，不要只看一次请求峰值
- 关注 CMM 是否持续单调增长
- 关注 OS available 是否持续下降到 2 GB 以下
- NPU 温度持续接近 90°C 时降低负载或增加散热
- 模型进程异常退出后检查 journal 和模型服务日志

## 参考基线

AX8860P 上的一次文本同传实测（2026-11-30）：

- runtime cgroup 内存：约 88–90 MB，峰值约 91 MB
- runtime 进程 RSS：约 120 MB
- 10 轮文本同传：CPU 时间 1.14s / 墙钟 13.27s
- 平均 CPU：约 0.09 核（约 8.6% 单核）
- 模型服务 RSS：约 10 GB
- OS available：约 6.2 GB
- CMM：约 14.6 / 49.1 GB

## 单会话边界

当前 runtime 是单会话设计，模型服务通常使用 `-np 1`。多人并发需要额外的任务队列、
模型实例或板卡扩容，不能直接通过增加浏览器连接数解决。
