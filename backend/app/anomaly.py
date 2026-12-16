"""Guardian's learned layer: an Isolation Forest over per-household order features.

The rule checks in store.py stay as they are. This adds a second opinion that can catch odd combinations no single
rule names. It is trained at import time on a synthetic baseline of honest behaviour (seeded, so deterministic) and
the hold threshold is the 99th percentile of the baseline's own scores, so about 1% of honest baseline orders trip it
by construction. If scikit-learn is missing, available() is False and the Guardian runs on rules alone.
"""
import random

try:
    import numpy as np
    from sklearn.ensemble import IsolationForest
except Exception:  # sklearn/numpy not installed: rules only
    np = IsolationForest = None

SEED = 2026
N_BASELINE = 600
FEATURES = ("dup_devices", "weeks", "qty_ratio", "concentration", "tier_push")


def features(dup_devices, weeks, qty, cap, others, tier_push):
    """One order as a vector. concentration only counts once the pool is big enough to mean something."""
    total = others + qty
    return [float(dup_devices), float(weeks), qty / cap, (qty / total) if total >= 20 else 0.0, 1.0 if tier_push else 0.0]


def baseline(n=N_BASELINE, seed=SEED):
    """Synthetic honest households: old-ish accounts, rarely a shared phone, modest orders, rarely tier-moving."""
    rng = random.Random(seed)
    rows = []
    for _ in range(n):
        cap = rng.choice([4, 6, 6, 6, 10])
        push = rng.random() < 0.08  # an honest bulk order can tip a tier; those are the big ones
        qty = rng.choice([cap // 2, cap - 1, cap]) if push else min(cap, rng.choice([1, 1, 2, 2, 3, 3, 4, cap]))
        others = rng.randint(0, 60)
        rows.append(features(1 if rng.random() < 0.04 else 0, rng.randint(3, 40), qty, cap, others, push))
    return rows


_model = None
_threshold = None


def _fit():
    global _model, _threshold
    if IsolationForest is None or _model is not None:
        return
    x = np.array(baseline())
    _model = IsolationForest(n_estimators=100, random_state=SEED).fit(x)
    _threshold = float(np.percentile(-_model.score_samples(x), 99))


def available():
    _fit()
    return _model is not None


def threshold():
    _fit()
    return _threshold


def score(vec):
    """Anomaly score (higher = stranger; roughly 0.3 typical to 0.7+ very odd), or None without scikit-learn."""
    _fit()
    if _model is None:
        return None
    return round(float(-_model.score_samples(np.array([vec]))[0]), 3)


def is_anomalous(s):
    return s is not None and s >= threshold()
