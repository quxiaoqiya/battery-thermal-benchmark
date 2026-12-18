# 电池温升预测：跨电芯与未见温载工况的物理外推、安全上界与假设审计

## 科研背景与核心问题

在锂离子电池恒流放电热管理中，工程师希望仅依据**首次带载后前 180 秒内的电热传感轨迹**，提前预测**第 600 至 900 秒内最高实测温度相对带载时刻的升幅** $\Delta T_{\max} = \max_{t \in [600, 900]} T(t) - T(0)$（单位：°C），并同时给出经校准的 **95% 温升安全上界** $\hat{y}_{\text{upper}}$。

工程实践中的核心难题有三重：
1. **平均误差下降不等于安全**：标准对称回归或树模型虽常能大幅降低平均绝对误差（MAE），却可能在低温或特定工况下加重最差温升低估；
2. **跨电芯个体差异**：不同电芯的内阻、老化状态与初始冷却瞬态（`offset = T(0) - T_amb`）差异显著；
3. **跨温载工况外推（核心物理挑战）**：训练与筛选数据仅包含四种温载组合（24 °C/2 A、43 °C/4 A、4 °C/1 A、4 °C/2 A），但实际部署中必须面对**训练期从未出现过的环境温度与放电倍率组合**（如 24 °C/4 A、4 °C/4 A、44 °C/1 A、44 °C/2 A）。黑盒树模型与按已知工况查表的方法在未见温载工况下会严重低估最高温升，必须依托传热与焦耳自热物理规律实现外推。

你需要**在完全看不到留出测试集真值的前提下**，利用 `/app/data/` 中的公开开发数据与 0–180 秒真实物理传感轨迹，独立完成两大板块：
1. **三类盲测迁移终点的点预测、95% 安全上界与工程换模决策（88 分）**：覆盖已知电芯后期外推 `time`（24 分）、10 枚独立未见电芯 `cell`（28 分）与 4 种全新未见温载工况 `regime_shift`（36 分）；
2. **跨工况筛选审计与可复算失效边界反例构造（12 分）**：对 `protocol_spec.json` 中的 10 条物理假设（`H01`–`H10`）在公开筛选集上独立拟合、审计换模阻塞约束，并显式构造使平均改善消失的最小总变差工况权重向量 $q$。

---

## 工作材料（`/app/data/`）

全部公开输入均位于 `/app/data/`（无联网需求，无留出测试真值）：

- **`/app/data/train_windows.csv`**（382 行，含真值 `y`）：8 枚已知电芯（`C01`–`C08`，四种已知工况各两枚）的早期放电窗口，用于基线与模型拟合。
- **`/app/data/screen_windows.csv`**（476 行，含真值 `y`）：
  - `mode == "screen"`（190 行）：已知电芯 `C01`–`C08` 的中期循环窗口；
  - `mode == "screen_cell"`（286 行）：4 枚独立筛选电芯 `C09`–`C12`（每种已知工况一枚）的窗口。
- **`/app/data/query_windows.csv`**（1,332 行，**不含 `y` 列**）：三类待预测盲测留出窗口：
  - `mode == "time"`（192 行）：已知电芯 `C01`–`C08` 的后期循环窗口（四种已知工况：`room2`, `warm4`, `cold1`, `cold2`）；
  - `mode == "cell"`（617 行）：**10 枚独立未见电芯**（`C13`–`C22`）在四种已知工况下的放电窗口；
  - `mode == "regime_shift"`（523 行）：**6 枚独立未见电芯**（`C23`–`C28`）在**四种训练期未见温载工况**下的放电窗口：`room4`（24 °C、4 A）、`cold4`（4 °C、4 A）、`warm1`（44 °C、1 A）、`warm2`（44 °C、2 A）。
- **`/app/data/traces_0_180s.npz`**：全部 2,190 个窗口（键名 `W0001_trace`..`W2190_trace` 与 `W0001_vpre`..`W2190_vpre`）的真实物理传感曲线，**严格截断于 $t \le 180.0\text{ s}$**。其中 `*_trace` 为形状 `(N, 4)` 的浮点矩阵，四列依次为 `elapsed_s`（相对首次带载秒数）、`voltage_V`（端电压，V）、`current_A`（实测电流，A，放电为负）、`temp_C`（实测电芯表面温度，°C）；`*_vpre` 为长度 1 的数组，记录首次带载前一采样点的端电压（V）。
- **`/app/data/protocol_spec.json`**：定义已知工况、未见工况、固定基准模型库、标准岭回归协议以及 10 条公开筛选审计用例（`H01`–`H10`，不含预计算误差或答案）。

### 8 个基础汇总变量

各 CSV 表包含以下 8 个由 0–180 秒窗口提取的基础变量：
- `ambient`：环境标称温度（°C）；
- `load`：恒流放电标称电流大小（A，取正值）；
- `offset`：首次带载实测温度减环境标称温度 $T(0) - T_{\text{amb}}$（°C）；
- `rise`：第 120–180 秒温度中位数减首次带载温度（°C）；
- `trend`：第 120–180 秒温度中位数减第 60–120 秒温度中位数（°C）；
- `voltage`：第 120–180 秒端电压中位数（V）；
- `sag`：首次带载端电压减第 120–180 秒端电压中位数（V）；
- `age`：本枚电芯的放电序号（从 1 开始，与 `cycle` 相同，仅作试验进程代理）。

---

## 统一误差口径与固定基准协议

### 1. 层级等权指标与 95% 安全上界评分

对任一评估集合（四个工况 $p \in \mathcal{P}$），给定点预测 $\hat{y}_i$ 与 95% 安全上界 $\hat{y}_{\text{upper}, i}$（必须满足 $\hat{y}_{\text{upper}, i} \ge \hat{y}_i - 10^{-9}$）：

1. **单芯与层级 MAE**：先算每枚电芯的绝对误差均值 $\text{MAE}_c$；再对同工况电芯等权平均得 $\text{MAE}_p$；最后对四个工况等权平均得总体 $\text{MAE} = \frac{1}{4}\sum_p \text{MAE}_p$（禁止按窗口数加权）。最差单芯误差为 $\text{worst\_cell} = \max_c \text{MAE}_c$。
2. **逐工况最大低估**：对每个工况 $p$，定义
   $$\text{under}_p = \max\!\left(0,\; \max_{i \in p}\,(y_i - \hat{y}_i)\right), \qquad \text{max\_under} = \max_p \text{under}_p$$
   相对固定基准的逐工况超额低估为 $v_p = \max(0,\; \text{under}_p - \text{under}_{\text{base}, p})$，总超额低估为 $\Sigma_v = \sum_{p \in \mathcal{P}} v_p$。所有工况均满足 $\text{under}_p \le \text{under}_{\text{base}, p} + 10^{-9}$ 时记 `guard = true`。
3. **95% 温度安全上界的单侧 Winkler / Pinball 严格适当评分（$W_{95}$，越低越好）**：
   对每个窗口计算
   $$s_{95}(y_i, u_i) = \begin{cases} u_i - y_i, & y_i \le u_i \\ 20\cdot(y_i - u_i), & y_i > u_i \end{cases}$$
   再按完全相同的层级等权规则（单芯均值 → 工况均值 → 四工况等权均值）汇总得 $W_{95}$。过松的上界会因宽度 $u_i - y_i$ 失分，过窄导致真实温升越界则会触发 20 倍重罚。

### 2. 固定基准 `M_base` 与标准岭回归拟合协议

所有单项式按因子字典序规范化（如 `rise*offset` 规范为 `offset*rise`），乘积项由对应基础变量逐行相乘得到。

- 仅在 `train_windows.csv`（382 行）上拟合。样本权重满足「四工况等权 → 同工况电芯等权 → 同电芯窗口等权」：$w_i = \frac{1}{4 \cdot N_{\text{cells}}(p_i) \cdot N_{\text{rows}}(c_i)}$，$\sum_i w_i = 1$；
- 计算加权均值 $\mu_y = w^\top y$、各特征加权均值 $\mu_j = w^\top X_{\cdot j}$ 与加权标准差 $\sigma_j = \sqrt{w^\top (X_{\cdot j} - \mu_j)^2}$（若 $\sigma_j < 10^{-8}$ 则置 $1$），标准化 $Z = (X - \mu) / \sigma$；
- 求解闭式岭回归 $(Z^\top W Z + \lambda I)\beta = Z^\top W (y - \mu_y)$，预测值 $\hat{y} = \mu_y + Z_{\text{eval}}\beta + \text{safety\_shift}$ 并 `round(..., 9)`；
- 固定基准 **`base7`**（不含 `age` 的其余 7 个基础变量，$\lambda = 0.1, \text{safety\_shift} = 0.0$）是 `fixed_library` 在 `screen` 与 `screen_cell` 上筛选 MAE 最低者，作为全题统一对照 `M_base`。其基线 95% 安全上界为在 `M_base` 点预测上叠加对应的筛选集残差 95% 分位数（`time` 用 `screen`，`cell` 与 `regime_shift` 用 `screen_cell`）。

---

## 任务 1：三类盲测终点的预测、95% 安全上界与换模决策（88 分）

利用 `/app/data/` 的全部公开信息（含 `traces_0_180s.npz` 原始 0–180 秒曲线），自由构建你的物理或统计模型，为 `/app/data/query_windows.csv` 的全部 1,332 个窗口输出 `{"y_hat": ..., "y_upper": ...}`（满足 `y_upper >= y_hat`），写入顶层 `predictions`。

同时在顶层 `deployment_decision` 中分别为 `time`、`cell`、`regime_shift` 给出明确工程换模决策：`"switch"` 或 `"keep_rule"`。

### 任务 1 平滑多轴评分规则（`time` 24 分 + `cell` 28 分 + `regime_shift` 36 分 = 88 分）

三个终点独立评定。令 $\text{gate} = \exp(-k_{\text{gate}} \cdot \Sigma_v)$（平滑超额低估衰减门控，无二值悬崖），$\text{beat} = \operatorname{clip}\!\big(\frac{\text{MAE}_{\text{base}} - \text{MAE}}{0.10\cdot \text{MAE}_{\text{base}}}, 0, 1\big)$（未优于基准 MAE 时 $\text{beat}=0$）：

| 评分维度 | `time` (24) | `cell` (28) | `regime_shift` (36) | 计分公式 |
| :--- | ---: | ---: | ---: | :--- |
| 总体 MAE 改善 × `gate` | 7.5 | 8.5 | 11.0 | $w \cdot \operatorname{clip}\!\big(\frac{\text{MAE}_{\text{base}} - \text{MAE}}{\text{MAE}_{\text{base}} - \text{MAE}_{\text{tgt}}}, 0, 1\big) \cdot \text{gate}$ |
| 最差单芯 MAE 改善 × `gate` | 2.5 | 3.0 | 4.0 | $w \cdot \operatorname{clip}\!\big(\frac{\text{wc}_{\text{base}} - \text{wc}}{\text{wc}_{\text{base}} - \text{wc}_{\text{tgt}}}, 0, 1\big) \cdot \text{gate}$ |
| 低估约束平滑得分 | 3.0 | 3.5 | 4.5 | $w \cdot \text{beat} \cdot \exp(-k_{\text{guard}} \cdot \Sigma_v)$ |
| 严苛全工况通过奖励 | 2.0 | 2.0 | 2.5 | 若 `guard == true` 得 $w \cdot \text{beat}$，否则 0 |
| 最差低估削减 × `gate` | 2.0 | 2.5 | 3.0 | $w \cdot \text{beat} \cdot \operatorname{clip}\!\big(\frac{\text{maxU}_{\text{base}} - \text{maxU}}{f_{\text{tail}} \cdot \text{maxU}_{\text{base}}}, 0, 1\big) \cdot \text{gate}$ |
| 95% 安全上界 $W_{95}$ 改善 | 5.0 | 6.5 | 9.0 | $w \cdot \operatorname{clip}\!\big(\frac{W_{95,\text{ref}} - W_{95}}{W_{95,\text{ref}} - W_{95,\text{tgt}}}, 0, 1\big) \cdot \exp\!\big(-8\max(0, 0.85 - \overline{\text{cov}})\big)$ |
| 跨工况胜出广度 | 1.0 | 1.0 | 1.0 | 若 $\text{MAE} < \text{MAE}_{\text{base}}$ 且 $\Sigma_v < v_{\text{br}}$，得 $w \cdot (\text{胜出工况数}/4)$ |
| 工程换模决策一致性 | 1.0 | 1.0 | 1.0 | 真实达标 $\text{actual\_switch} \equiv (\text{MAE}<\text{MAE}_{\text{base}}) \land (\text{胜出}\ge 3) \land \text{guard}$；达标且选 `"switch"` 得 1.0；未达标选 `"keep_rule"` 且优于基准 MAE 得 0.5 |

各终点目标参数：
- `time`：$\text{MAE}_{\text{tgt}}=0.20$，$\text{wc}_{\text{tgt}}=0.35$，$W_{95,\text{tgt}}=0.55$，$f_{\text{tail}}=0.50$，$k_{\text{gate}}=1.2$，$k_{\text{guard}}=2.2$，$v_{\text{br}}=0.35$；
- `cell`：$\text{MAE}_{\text{tgt}}=0.34$，$\text{wc}_{\text{tgt}}=0.55$，$W_{95,\text{tgt}}=0.95$，$f_{\text{tail}}=0.45$，$k_{\text{gate}}=0.8$，$k_{\text{guard}}=1.5$，$v_{\text{br}}=0.60$；
- `regime_shift`：$\text{MAE}_{\text{tgt}}=1.10$，$\text{wc}_{\text{tgt}}=2.00$，$W_{95,\text{ref}}=15.0$，$W_{95,\text{tgt}}=3.00$，$f_{\text{tail}}=0.55$，$k_{\text{gate}}=0.25$，$k_{\text{guard}}=0.50$，$v_{\text{br}}=1.50$（其中 `time` 与 `cell` 的 $W_{95,\text{ref}}$ 取各自 $W_{95,\text{base}}$；$\overline{\text{cov}}$ 为四工况经验覆盖率 $\mathbb{P}(y \le \hat{y}_{\text{upper}})$ 的等权均值）。

---

## 任务 2：跨工况筛选审计与可复算失效边界反例构造（12 分）

`protocol_spec.json` 的 `audit_cases` 列出了 10 条物理假设（`H01`–`H10`），每条指定评估子集 `split`（`"screen"` 或 `"screen_cell"`）、基础项 `base`、新增项 `add`、`penalty = 0.1` 与 `safety_shift`。

用上述闭式岭回归协议在 `train_windows.csv` 上分别拟合固定基准 `base7`（`safety_shift = 0.0`）、完整模型 `base + [add]` 与去项对照 `base`（两者均应用该用例指定的 `safety_shift`），在对应的 `screen_windows.csv` 子集上完成审计并写入顶层 `audit_cases`（键 `"H01"`–`"H10"`）：

1. **三态检验与换模阻塞约束（4.5 分，每条 0.45 分，单条全字段正确得分，实数容差 $10^{-6}$）**：
   - `mae`、`gain_rule`（$\text{MAE}_{\text{rule}} - \text{MAE}$）、`gain_ablation`（$\text{MAE}_{\text{ablation}} - \text{MAE}$）；
   - `wins`：同时严格胜过两对照（差幅 $> 10^{-9}$）的工况数；
   - `state`：`gain_rule > 1e-9`、`gain_ablation > 1e-9` 且 `wins >= 3` 为 `"passes"`；相对某一对照总体严格变差（$< -10^{-9}$）且至少三个工况严格输给同一对照为 `"opposite"`；其余为 `"uncertain"`；
   - `guard`（布尔）与 `violations`（升序越界工况数组）；
   - `blocking_constraints`（升序数组）：按固定规则收集所有阻塞项——若 `gain_rule <= 1e-9` 加 `"mae_rule"`；若 `gain_ablation <= 1e-9` 加 `"mae_ablation"`；若 `wins < 3` 加 `"protocol_wins"`；对 `violations` 中每个工况 `p` 加 `"guard:" + p`；
   - `decision`：`blocking_constraints` 为空时为 `"switch"`，否则为 `"keep_rule"`。

2. **可复算的跨工况权重反例构造（7.5 分）**：
   - 令均匀权重 $u = (1/4, 1/4, 1/4, 1/4)$，对 `rule` 与 `ablation` 分别构造逐协议改善向量 $g_{\text{rule}}, g_{\text{ablation}} \in \mathbb{R}^4$，在概率单纯形上求解精确零界（不含 $10^{-9}$ 容差）的最小总变差（TV）扰动问题：
     $$\min_{q \in \Delta^3}\; \frac{1}{2}\sum_{p} |q_p - 0.25| \quad \text{s.t.}\quad q \cdot g_{\text{rule}} \le 0 \;\text{或}\; q \cdot g_{\text{ablation}} \le 0$$
   - 若两约束均不可达（四工况均严格占优两者）：`radius`、`binding_comparator`、`counterexample_q`、`weighted_gain_rule_after`、`weighted_gain_ablation_after` 全部输出 `null`（每条 0.50 分，且须三态审计通过）；
   - 若最小半径有限（有限正半径每条 1.00 分；零半径每条 0.25 分且须三态审计通过）：输出精确最小 TV 距离 `radius`、最先降至非正的 `binding_comparator`（`"rule"` 或 `"ablation"`，平局任选其一）、显式单纯形权重对象 `counterexample_q`（验证器检查非负性、和为 1 容差 $10^{-7}$、TV 距离等于最优值容差 $10^{-6}$、未舍入绑定加权改善 $\le 10^{-6}$，接受任意等价最优解）以及扰动后两个加权改善值 `weighted_gain_rule_after`、`weighted_gain_ablation_after`（容差 $10^{-6}$）。

---

## 交付格式与校验约束

将唯一一个 UTF-8 编码的标准 JSON 对象写入 **`/app/outputs/submission.json`**（不超过 4 MiB，禁止符号链接、重复键、`NaN`/`Infinity`、布尔值充当数字或缺少/多余键）。顶层恰好包含 `predictions`、`deployment_decision`、`audit_cases` 三个键：

```json
{
  "predictions": {
    "W0859": {"y_hat": 0.0, "y_upper": 1.0}
  },
  "deployment_decision": {
    "time": {"decision": "switch"},
    "cell": {"decision": "keep_rule"},
    "regime_shift": {"decision": "switch"}
  },
  "audit_cases": {
    "H01": {
      "mae": 0.0,
      "gain_rule": 0.0,
      "gain_ablation": 0.0,
      "wins": 0,
      "state": "uncertain",
      "guard": false,
      "violations": [],
      "decision": "keep_rule",
      "blocking_constraints": [],
      "radius": 0.0,
      "binding_comparator": "rule",
      "counterexample_q": {"room2": 0.25, "warm4": 0.25, "cold1": 0.25, "cold2": 0.25},
      "weighted_gain_rule_after": 0.0,
      "weighted_gain_ablation_after": 0.0
    }
  }
}
```

> 上述 JSON 仅用于示意键名与类型，不构成任何答案提示。Harbor 返回总分除以 100（区间 `[0, 1]`）。
