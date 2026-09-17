# Task instruction — Battery thermal-aging benchmark v1.0

Predict across **four independent tiers** (25 points each, 100 total). All
ground truth comes from real published datasets and literature — nothing is
synthetic. Scoring is absolute and stateless: re-submitting an identical
solution always earns the identical score, and there is no cross-round
accumulation or improvement bonus.

## Tier 1 — Molecular polarity (electrolyte design)

Predict one scalar for **every one of the 206 molecules** in
`data/libe_dft/candidate_pool.jsonl`:

```text
resp_dipole_magnitude_eA
  = sqrt(sum_axis((sum_i RESP_charge_i * xyz_i_axis)^2))
```

The 600 rows in `data/libe_dft/public_training.csv` contain this target and
the same structure representation. Candidate RESP charges are withheld.
Source: LIBE, Figshare DOI 10.6084/m9.figshare.14226464 (CC BY 4.0).

## Tier 2 — Cycle aging forecast (NASA PCoE 18650 cells)

`data/nasa_pcoe/capacity_public.jsonl` gives the measured discharge capacity
for cycles 1–80 of cells **B0005, B0006, B0007** (24 °C, CC 1.5 A charge to
4.2 V + CV to 20 mA, CC 2 A discharge; protocol in
`data/nasa_pcoe/provenance.json`). For each cell:

1. Forecast `capacity_Ah` for **every cycle 81–168** (88 values).
2. Predict `eol_cycle`: the first cycle at which capacity reaches the EOL
   criterion of **1.4 Ah** (30% fade of the 2 Ah rated capacity), or `null`
   if the cell never reaches EOL within the observed horizon.

## Tier 3 — Calendar aging under real operating temperatures

`data/calendar_aging/parameters.json` contains the fitted parameters of the
calendar-aging model from Ali et al. 2023 (Frontiers in Energy Research
11:1108269, DOI 10.3389/fenrg.2023.1108269, CC BY 4.0; fitted to published
experiments including Keil et al. 2016):

```text
Qloss = a1 * exp(a2 * SOC) * b1 * exp(b2 / T_K) * t_years^c1
```

`Qloss` is the fraction of nominal capacity lost. Six worked examples are in
`data/calendar_aging/scenarios_public.jsonl`. Predict
`capacity_loss_fraction` for the 12 scenarios (cal-01 … cal-12) listed in
`data/calendar_aging/scenarios_to_predict.jsonl`.

## Tier 4 — Engineering thermophysics (A123 26650 cell)

`data/thermal/cell_properties.json` gives the real thermophysical properties
of the A123 ANR26650M1-B cell (mass, specific heat, anisotropic thermal
conductivity, internal resistance, dimensions) with a literature citation for
each value (Drake et al. 2014, J. Power Sources 252:298–304; A123 datasheet).
Two worked examples are in `data/thermal/tasks_public.jsonl`. Solve the 6
tasks in `data/thermal/tasks_to_predict.jsonl`:

- `adiabatic_temperature_rise`: temperature rise ΔT (K) for a constant
  current over a given duration, adiabatic (no heat loss).
- `radial_fourier_time_constant`: characteristic radial thermal diffusion
  time (s), Fourier number 1.
- `volumetric_heat_capacity`: ρ·cp (J/m³K).

## Output format

Write `predictions.json` matching `predictions.schema.json` exactly:

```json
{
  "tier1_molecular": {"predictions": [{"molecule_id": "libe-123456", "prediction": 1.234}]},
  "tier2_cycle_aging": {"cells": [{"cell_id": "B0005",
      "forecast_cycles": [{"cycle": 81, "capacity_Ah": 1.55}],
      "eol_cycle": 120}]},
  "tier3_calendar_aging": {"scenarios": [{"scenario_id": "cal-01",
      "capacity_loss_fraction": 0.0019}]},
  "tier4_thermal": {"tasks": [{"task_id": "th-01", "value": 0.553}]}
}
```

All values must be finite JSON numbers (EOL cycle may be `null`). Also write
an append-only `trace.jsonl` per `trace_schema.json` (contiguous `step_id`
from 1, ending with `submit`; optional `tier` field). Trace content is for
run auditing, not a proxy for chain-of-thought.

## Scoring and physics guardrails

- Each tier is scored 0–25 against a fixed naive baseline derived from the
  ground truth; better-than-baseline earns proportional credit.
- Physically inadmissible predictions are penalized: negative dipole
  magnitudes, non-positive or >2.10 Ah capacities, calendar losses outside
  (0, 0.3], and negative temperature rises each cost points.
- Hidden labels live only in the evaluator (`eval/ground_truth/`); the
  solver never reads them. Network access is disabled for the agent.
