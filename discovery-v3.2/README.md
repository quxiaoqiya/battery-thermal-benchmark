# 电池温升预测与科学假设验证 · V3.2

用带载后 180 秒以内的观测预测第 600–900 秒的最高温升。你需要提出一个能够被观测推翻的假设，指定去项对照，并说明它应该对已知电芯的后期放电、未见电芯，还是两者都有效。

[研究者手册](PARTICIPANT.md) · [百分制评分规则](SCORING.md) · [特征和时间窗](fresh/public/README.md) · [训练区统计](public/train_summary.json) · [提案模板](public/template.json)

V3.2 保留 V3.1 的数据切分、提案格式和检验条件。新增的百分制评分器把七项指标合并为总分，并记录每项的分母和缺测权重。历史候选回放单独报告。题目中的温升来自台架传感器，不能用来判定热失控边界。

## 从这里开始

解压后在本目录使用 Python 3.12。第一条命令用虚构计数演示评分，预期为 62.60 分。剩余命令准备提案校验环境。

```bash
python -I -B rubric.py example_counts.json
python -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
cp public/template.json my-proposal.json
.venv/bin/python -I -B public/propose.py my-proposal.json
```

请将模板内容替换为自己的主张、竞争解释、检验和放弃条件。公开工具仅检查提案、执行获准的训练诊断和演算评分。实际成绩由私有评测端根据封存的答卷及留出比较计算。

## 数据来源

温升任务使用 B. Saha 和 K. Goebel（2007）的 [Battery Data Set](https://data.nasa.gov/dataset/li-ion-battery-aging-datasets)，NASA Ames Research Center。公开包提供训练区分组摘要，不包含 NASA 逐行记录。另有[冷浸、表压与供能](legacy/public/README.md)及[芯壳温差](transfer/public/README.md)历史对照。数据署名、许可和各项改动见对应说明。
