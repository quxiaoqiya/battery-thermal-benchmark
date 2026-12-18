**[V5.0 物理外推与安全上界盲测 · 参试者入口](discovery-v5.0/README.md)**　[完整题面与评分规则](discovery-v5.0/instruction.md) · [下载公开研究包](https://github.com/quxiaoqiya/battery-thermal-benchmark/releases/tag/discovery-v5.0)

仅基于带载后前 180 秒真实电热轨迹，完成已知电芯后期（`time`）、10 枚独立未见电芯（`cell`）与 4 种全新未见温载工况（`regime_shift`，24 °C/4 A、4 °C/4 A、44 °C/1 A、44 °C/2 A）的点预测、95% 安全上界校准及跨工况反例构造；全部 1,332 个测试真值严格隔离，本仓仅公开无标签参试材料。历史版本 [V3.2 研究材料](discovery-v3.2/README.md)（[七项评分细则](discovery-v3.2/SCORING.md) · [研究者手册](discovery-v3.2/PARTICIPANT.md)）与 [V3.1 研究材料](discovery-v3.1/README.md) 仍可查阅。下方保留 V1.0 四层测试说明。

---

# Battery thermal-aging benchmark v1.0 — 测试集（给被测模型）

本文件夹只用于**测试**：给被测模型的全部输入。不含任何真值、不含评分器、
不含参考解。评分用配套的 `battery_benchmark_evaluator_v1.0`（评测方持有）。

## 内容

```text
data/                  公开输入（无答案）
  libe_dft/            600 训练行 + 206 候选分子        (tier 1)
  nasa_pcoe/           B0005/6/7 循环 1-80 实测容量      (tier 2)
  calendar_aging/      Ali 2023 参数 + 示例 + 待测场景    (tier 3)
  thermal/             A123 26650 热物性 + 示例 + 待测任务 (tier 4)
instruction.md         四层题目（每层 25 分，共 100）
predictions.schema.json 提交格式
trace_schema.json      过程记录格式
tests/                 test_agent.sh + validate_submission.py（仅结构验证）
Dockerfile.agent       代理镜像（同样不含真值/评分器）
```

## 测试流程

1. 将整个文件夹交给被测模型，要求：只阅读 `instruction.md` 和 `data/`，
   产出 `predictions.json`（对齐 `predictions.schema.json`）和
   `trace.jsonl`（对齐 `trace_schema.json`）
2. 在提交所在目录做结构自检：
   ```bash
   /path/to/battery_benchmark_participant_v1.0/tests/test_agent.sh [predictions.json] [trace.jsonl]
   ```
3. 把两个文件交给评测方，用评价集评分：
   ```bash
   python3 /path/to/battery_benchmark_evaluator_v1.0/evaluate.py predictions.json
   ```

## 防作弊边界

- `data/` 中所有 `*_to_predict.jsonl` 只含条件不含答案
- 本包内不存在参考解、真值或评分逻辑，模型无法从这里获得答案
- 测试时应关闭网络；所有数据本地可得
