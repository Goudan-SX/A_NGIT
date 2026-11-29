# 辅助模型对比：GLM-Z1-9B vs Qwen3-8B

测试时间：2026-11-29
任务：证据审查（scam / protective）
同一提示词、temperature=0、max_tokens=500。

| 模型 | 诈骗样本耗时/结果 | 保护性样本耗时/结果 | 结论 |
|---|---|---|---|
| THUDM/GLM-Z1-9B-0414 | 约 57.2 秒，JSON 正确 | 60 秒超时 | 太慢，不适合后台高频任务 |
| Qwen/Qwen3-8B | 约 19.7 秒，verdict=scam，evidence 正确 | 约 12.7 秒，verdict=protective | 更快、结果正确，选中 |

## 决策

辅助链路切换为：

```text
SILICONFLOW_AUX_MODEL=Qwen/Qwen3-8B
```

API Key 使用 Qwen3-8B 的 SiliconFlow Key；保留独立配置项，后续可单独替换。

## 边界

- 模型延迟受服务端负载影响，单次仍可能到 20–30 秒；
- 只用于后台/离线/人工触发，不进托盘实时主链路；
- 图片像素仍由 Qwen3.5-4B 视觉模型处理，Qwen3-8B 是纯文本模型。
