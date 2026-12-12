"""Versioned warning-onset metric for protocol-aligned exploratory rescoring.

Legacy prediction_metrics results remain immutable. A warning window is [onset-h, onset).
Monitoring exposure uses the left-held eligibility mask, subtracting the exact union of
warning windows. An alert is a raw threshold crossing, not a rising eligibility edge.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np


@dataclass(frozen=True)
class WarningRun:
    timestamps: np.ndarray
    low: np.ndarray
    high: np.ndarray
    false_mask: np.ndarray
    event_candidates: tuple[np.ndarray, ...]
    onsets: np.ndarray
    observable_events: int
    nonwarning_seconds: float


def prepare_warning_run(timestamps, scores, events, eligible_mask, horizon_seconds):
    t = np.asarray(timestamps, dtype=np.int64)
    s = np.asarray(scores, dtype=float)
    e = np.asarray(eligible_mask, dtype=bool)
    if (t.ndim != 1 or len(t) == 0 or s.shape != t.shape or e.shape != t.shape
            or events.active_mask.shape != t.shape or np.any(np.diff(t) <= 0)
            or not np.isfinite(s).all() or not np.isfinite(horizon_seconds)
            or horizon_seconds <= 0):
        raise ValueError("invalid warning-run inputs")
    eligible = e & ~events.active_mask
    horizon_ns = int(round(horizon_seconds * 1e9))
    if horizon_ns <= 0:
        raise ValueError("warning horizon below timestamp resolution")
    previous = np.r_[-np.inf, s[:-1]]
    # Only samples with a possible raw threshold crossing can affect a sweep.
    indices = np.flatnonzero(eligible & (s > previous))
    candidate_t = t[indices]
    warning = np.zeros(len(indices), dtype=bool)
    candidates, intervals = [], []
    observable = 0
    for onset in events.onsets_ns:
        start = int(onset) - horizon_ns
        stop = int(onset)
        opportunity = (t >= start) & (t < stop)
        observable += int(np.any(eligible & opportunity))
        in_window = (candidate_t >= start) & (candidate_t < stop)
        warning |= in_window
        candidates.append(np.flatnonzero(in_window))
        if intervals and start <= intervals[-1][1]:
            intervals[-1] = (intervals[-1][0], max(stop, intervals[-1][1]))
        else:
            intervals.append((start, stop))
    # Integer-nanosecond overlap prevents double subtraction for overlapping windows.
    duration = np.diff(t)
    overlap = np.zeros(len(duration), dtype=np.int64)
    for start, stop in intervals:
        overlap += np.maximum(0, np.minimum(t[1:], stop) - np.maximum(t[:-1], start))
    nonwarning = float(np.sum((duration - overlap)[eligible[:-1]]) * 1e-9)
    return WarningRun(candidate_t, previous[indices], s[indices], ~warning,
                      tuple(candidates), events.onsets_ns.copy(), observable, nonwarning)


def _batch(run, thresholds):
    """For each threshold, greedily assign one crossing per event in onset order."""
    rising = ((run.low[None, :] < thresholds[:, None])
              & (thresholds[:, None] <= run.high[None, :]))
    false = rising[:, run.false_mask].sum(axis=1)
    lead = np.full((len(thresholds), len(run.onsets)), np.nan)
    for event_index, columns in enumerate(run.event_candidates):
        if not len(columns):
            continue
        hits = rising[:, columns]
        rows = np.flatnonzero(hits.any(axis=1))
        if not len(rows):
            continue
        chosen = columns[np.argmax(hits[rows], axis=1)]
        lead[rows, event_index] = (
            run.onsets[event_index] - run.timestamps[chosen]) * 1e-9
        rising[rows, chosen] = False
    return false, lead


def _aggregate(runs, thresholds):
    counts, leads = zip(*(_batch(run, thresholds) for run in runs), strict=True)
    return np.sum(counts, axis=0), np.concatenate(leads, axis=1)


def _summary(runs, threshold, false, lead, reaction_seconds):
    exposure = sum(r.nonwarning_seconds for r in runs)
    if exposure <= 0:
        raise ValueError("no valid non-warning monitoring exposure")
    observed = sum(r.observable_events for r in runs)
    events = len(lead)
    finite = lead[np.isfinite(lead)]
    detected = len(finite)
    timely = int(np.sum(finite >= reaction_seconds))
    return {"threshold": float(threshold), "events": events,
            "observable_events": observed, "detected": detected,
            "missed": events - detected, "timely_detected": timely,
            "event_recall": detected / events if events else None,
            "observable_event_recall": detected / observed if observed else None,
            "timely_recall": timely / events if events else None,
            "false_alerts": int(false), "nonwarning_seconds": exposure,
            "false_alarms_per_minute": float(false / (exposure / 60)),
            "event_precision": detected / (detected + false) if detected + false else 0.0,
            "median_lead_seconds": float(np.median(finite)) if detected else None,
            "lead_times_seconds": finite.tolist()}


def score_threshold(runs, threshold, *, reaction_seconds=0.5):
    runs = tuple(runs)
    if not runs or not np.isfinite(threshold) or not np.isfinite(reaction_seconds) or reaction_seconds < 0:
        raise ValueError("invalid threshold scoring inputs")
    false, lead = _aggregate(runs, np.array([threshold]))
    return _summary(runs, threshold, false[0], lead[0], reaction_seconds)


def exact_validation_threshold(runs, *, max_false_alarms_per_minute=0.2,
                               reaction_seconds=0.5, chunk_size=128):
    """Sweep every distinct crossing state, including all-off, without fitting.

    Crossing at i holds for previous_score < threshold <= current_score.
    Its state can change only at a finite endpoint. No score interpolation or
    test data enters this validation-only search.
    """
    runs = tuple(runs)
    if (not runs or chunk_size <= 0 or not np.isfinite(max_false_alarms_per_minute)
            or max_false_alarms_per_minute < 0 or not np.isfinite(reaction_seconds)
            or reaction_seconds < 0):
        raise ValueError("invalid threshold sweep inputs")
    exposure = sum(r.nonwarning_seconds for r in runs)
    if exposure <= 0:
        raise ValueError("no valid non-warning monitoring exposure")
    if not sum(len(r.onsets) for r in runs):
        raise ValueError("validation must contain events")
    endpoints = np.concatenate([a[np.isfinite(a)] for r in runs for a in (r.low, r.high)])
    upper = np.nextafter(endpoints.max(), np.inf) if len(endpoints) else 0.0
    if not np.isfinite(upper):
        raise ValueError("no finite all-off threshold")
    candidates = np.unique(np.r_[endpoints, upper])
    best = None
    for start in range(0, len(candidates), chunk_size):
        chunk = candidates[start:start + chunk_size]
        false, lead = _aggregate(runs, chunk)
        for i in np.flatnonzero(false / (exposure / 60) <= max_false_alarms_per_minute):
            finite = lead[i, np.isfinite(lead[i])]
            detected = len(finite)
            median = float(np.median(finite)) if detected else 0.0
            precision = detected / (detected + false[i]) if detected + false[i] else 0.0
            key = (detected, median, precision, float(chunk[i]))
            if best is None or key > best[0]:
                best = (key, _summary(runs, chunk[i], false[i], lead[i], reaction_seconds))
    if best is None:
        raise RuntimeError("no feasible operating point")
    return {**best[1], "candidate_thresholds": len(candidates),
            "selected_on": "validation", "max_false_alarms_per_minute": max_false_alarms_per_minute}
