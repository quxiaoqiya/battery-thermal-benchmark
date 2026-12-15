"""V3.2 scoring arithmetic. Only the organizer's verified pipeline supplies official counts."""
import argparse
import json
from fractions import Fraction
from pathlib import Path

VERSION = "3.2"
WEIGHTS = dict(valid=5, diversity=10, support=25, f1=15, generalization=15, transfer=10, guard=20)
FIELDS = ("submitted valid pairs distinct registered supported opposite wins comparisons "
          "tp fp fn answered assessable cell_wins cell_runs guard_passes deployments").split()


def require(ok, why):
    if not ok:
        raise ValueError(why)


def validate(c):
    require(type(c) is dict and set(c) == set(FIELDS), "Unexpected count fields")
    require(all(type(v) is int and v >= 0 for v in c.values()), "Expected nonnegative integers")
    runs = c["cell_runs"]
    require(runs > 0 and c["submitted"] == 3*runs and c["deployments"] == 2*runs,
            "Each batch needs three proposal slots and both deployment endpoints")
    require(runs <= c["valid"] <= c["submitted"], "Each batch needs a viable proposal")
    # For batches with 1,2,3 valid proposals the pair counts are 0,1,3.
    triples = c["pairs"] - c["valid"] + runs
    doubles = c["valid"] - runs - 2*triples
    require(min(triples, doubles, runs-triples-doubles) >= 0 and c["distinct"] <= c["pairs"],
            "Inconsistent within-batch pair counts")
    require(runs <= c["registered"] <= 2*c["valid"], "Invalid endpoint count")
    require(c["assessable"] == c["supported"] + c["opposite"] <= c["registered"],
            "Invalid outcome counts")
    require(c["tp"] + c["fn"] == c["opposite"] and c["fp"] <= c["supported"] and
            c["tp"] + c["fp"] <= c["answered"] <= c["assessable"], "Invalid review counts")
    require(c["comparisons"] == 4*c["registered"] and
            3*c["supported"] <= c["wins"] <= c["comparisons"] - 3*c["opposite"],
            "Invalid protocol wins")
    require(c["cell_wins"] <= runs and c["guard_passes"] <= c["deployments"], "Invalid deployments")


def pool(records):
    records = list(records)
    require(records, "Empty aggregate")
    for record in records:
        validate(record)
    return {name: sum(record[name] for record in records) for name in FIELDS}


def display(value):
    """Round a nonnegative rational to cents, nearest with ties up."""
    cents = int(value * 100 + Fraction(1, 2))
    return f"{cents//100}.{cents%100:02d}"


def score(counts):
    """Micro-aggregate first. Exact rational sum. Undefined terms earn no credit."""
    validate(counts)
    c = counts
    ratios = {
        "valid": (c["valid"], c["submitted"]),
        "diversity": (c["distinct"], c["pairs"]),
        "support": (c["supported"], c["registered"]),
        "f1": (2*c["tp"], 2*c["tp"] + c["fp"] + c["fn"]),
        "generalization": (c["wins"], c["comparisons"]),
        "transfer": (c["cell_wins"], c["cell_runs"]),
        "guard": (c["guard_passes"], c["deployments"]),
    }
    require(list(ratios) == list(WEIGHTS) and sum(WEIGHTS.values()) == 100, "Invalid rubric")
    components = {}
    total = Fraction(0)
    missing = []
    for name, (n, d) in ratios.items():
        w = WEIGHTS[name]
        defined = d > 0 and (name != "f1" or c["opposite"] > 0)
        if not defined:
            missing.append(name)
        ratio = Fraction(n, d) if defined else None
        earned = w * ratio if defined else Fraction(0)
        components[name] = dict(n=n, d=d, weight=w, rate=float(ratio) if defined else None,
                                points=float(earned), points_exact=str(earned), points_display=display(earned))
        total += earned
    unresolved = sum(WEIGHTS[k] for k in missing)
    return dict(score=float(total), score_exact=str(total), upper=float(total+unresolved),
                score_display=display(total), upper_display=display(total+unresolved),
                complete=not missing, missing=missing, assessed_weight=100-unresolved,
                counts=c.copy(), components=components)


def unique_fields(pairs):
    require(len(pairs) == len(dict(pairs)), "Duplicate JSON field")
    return dict(pairs)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path, help="One count object, or an array of batches")
    data = json.loads(parser.parse_args().input.read_text(encoding="utf-8"), object_pairs_hook=unique_fields)
    print(json.dumps(score(pool(data) if isinstance(data, list) else data), indent=2, allow_nan=False))
