**[V3.2 科学发现靶子 · 研究者入口](discovery-v3.2/README.md)**　[七项百分制评分细则](discovery-v3.2/SCORING.md) · [研究者手册](discovery-v3.2/PARTICIPANT.md) · [下载研究包](https://github.com/quxiaoqiya/battery-thermal-benchmark/releases/tag/discovery-v3.2)

用带载后 180 秒内的观测提出温升假设，分别检验已知电芯后期和未见电芯。V3.2 增加了可独立运行的百分制计算器和示例计数。[V3.1 研究材料](discovery-v3.1/README.md)仍可查阅。下方保留 V1.0 四层测试说明。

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
