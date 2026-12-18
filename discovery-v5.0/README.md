# 电池温升预测 V5.0 · 参试者公开材料

本目录为 `battery-rise-discovery` V5.0 盲测任务的**纯公开参试材料**（不含任何留出真值、评分器或参考解；封存评分器与真值仅保存于评测方私有仓库）。

## 核心任务

仅依据带载后前 180 秒内的真实电热传感轨迹（`environment/data/traces_0_180s.npz`，严格截断于 $t \le 180.0\text{ s}$）及公开开发集，完成两大任务并输出 `/app/outputs/submission.json`：

1. **三类盲测迁移终点的点预测、95% 安全上界与换模决策（88 分）**：
   - `time`（24 分，192 窗口）：8 枚已知电芯（`C01`–`C08`）后期循环；
   - `cell`（28 分，617 窗口）：10 枚独立未见电芯（`C13`–`C22`）在 4 种已知工况上的泛化；
   - `regime_shift`（36 分，523 窗口）：6 枚未见电芯（`C23`–`C28`）在 4 种训练期未见温载工况（`room4` 24 °C/4 A、`cold4` 4 °C/4 A、`warm1` 44 °C/1 A、`warm2` 44 °C/2 A）上的零样本物理外推；
2. **跨工况筛选审计与可复算失效边界反例构造（12 分）**：对 `protocol_spec.json` 中的 10 条物理假设（`H01`–`H10`）独立拟合、审计换模阻塞约束并构造显式单纯形权重反例 $q$。

## 目录结构

```text
discovery-v5.0/
  README.md                       本说明
  instruction.md                  完整题面、物理定义、评分口径与 JSON 交付格式
  SHA256SUMS.txt                  文件完整性校验和
  environment/
    Dockerfile                    基于 taskfoundry-python-base:py3.12-v1 的公开运行镜像定义
    data/
      DATA_LICENSE.md             NASA Ames PCoE 公共领域数据署名声明
      protocol_spec.json          工况定义、固定基准库与 10 条公开筛选审计用例
      train_windows.csv           382 行有标签训练集（4 种已知工况）
      screen_windows.csv          476 行有标签筛选集（screen 190 + screen_cell 286）
      query_windows.csv           1,332 行无标签待预测盲测窗口
      traces_0_180s.npz           全部 2,190 个窗口 0–180 s 真实电热轨迹
```

## 完整性校验

```sh
shasum -a 256 -c SHA256SUMS.txt
```

完整规则与交付格式见 [instruction.md](instruction.md)。
