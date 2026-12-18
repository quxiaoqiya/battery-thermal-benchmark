# Data Attribution & License Notice

The 28-cell discharge trajectories and window summaries in this task are derived from the
**NASA Ames Prognostics Center of Excellence (PCoE) Battery Data Set**:

> Saha, B., and Goebel, K. (2007). *Battery Data Set*, NASA Ames Prognostics Data
> Repository, NASA Ames Research Center, Moffett Field, CA.

As a work produced by employees of the United States Federal Government (NASA), the
original dataset is in the public domain in the United States (17 U.S.C. § 105) and is
provided "as is" without warranty of any kind. Neither NASA nor the original data
donors endorse this benchmark or assume liability for its use.

Blind evaluation hygiene:
- Cell identifiers are anonymized (`C01`–`C28`) and windows are indexed `W0001`–`W2190`.
- Non-equilibrated chamber-switch transients (`|offset| > 4.0 °C`) are excluded.
- Every trajectory in `traces_0_180s.npz` is strictly truncated at `elapsed_s <= 180.0 s`.
- All 1,332 query labels (`W0859`–`W2190`) are stored only in the isolated verifier.
