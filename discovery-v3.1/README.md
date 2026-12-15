# 电池温升预测与科学假设验证 · V3.1

在带载后的第 180 秒，能否根据早期温度、电压和负载，判断随后第 600–900 秒的最高温升？请提出一个可以被独立观测推翻的预测，说明去掉哪个因素可检验它，并写下何时应该放弃这个判断。

[研究者手册](PARTICIPANT.md) · [特征和时间窗](fresh/public/README.md) · [训练统计](public/train_summary.json) · [提案模板](public/template.json)

## 先提交一条可检验的假设

在本目录中使用 Python 3.12。把模板另存为 `my-proposal.json`，改写主张、竞争解释、去项对照、待检验的新增项和可证伪条件。最后一条命令检查格式并输出规范化提案。

```bash
python -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
cp public/template.json my-proposal.json
.venv/bin/python -I -B public/propose.py my-proposal.json
```

## 组织一次对照实验

每组每轮有三次提案机会。先锁定拟合区的假设，再用独立筛选区选模型。评审在最终观测揭晓前判断每项主张能否成立。评测方分别报告已知芯后期与未见电芯的平均绝对误差（MAE）、四种工况的最大低估，以及相对固定规则和去项对照的改善。主张只按预先声明的终点评价。

如需比较相同候选下的选择策略，另有[冷浸、表压和供能](legacy/public/README.md)及[芯壳温差](transfer/public/README.md)两组历史材料。独立提案与历史回放分别报告。该目录独立于仓库根目录的四层 V1.0 题，沿用 V1.0 的评分器无法评估 V3.1。

## 数据与复核范围

温升任务采用 B. Saha 和 K. Goebel（2007）发布的 [Battery Data Set](https://data.nasa.gov/dataset/li-ion-battery-aging-datasets)，NASA Ames Research Center。公开包提供拟合区分组统计和实验代码。NASA 单行记录、筛选与测试目标由组织者分阶段管理。仅凭本目录可以检查提案和运行历史开发诊断，不能计算独立留出成绩。其余数据的署名、许可和处理方式详见各任务说明。

放电序号是试验进程的代理。传感器记录的温升不能直接确定内部热点或热失控边界。
