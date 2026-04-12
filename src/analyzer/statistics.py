"""Compute aggregate statistics over a list of DltMessages."""
from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass, field
from typing import Dict, List, Tuple

from src.core.dlt_message import DltMessage, LogLevel, MessageType


@dataclass
class DltStatistics:
    total: int = 0
    by_level: Dict[str, int] = field(default_factory=dict)
    by_app: Dict[str, int] = field(default_factory=dict)
    by_ctx: Dict[str, int] = field(default_factory=dict)
    by_ecu: Dict[str, int] = field(default_factory=dict)
    # (app_id, ctx_id) → count
    by_app_ctx: Dict[Tuple[str, str], int] = field(default_factory=dict)
    # errors and warnings per app
    errors_by_app: Dict[str, int] = field(default_factory=dict)
    warnings_by_app: Dict[str, int] = field(default_factory=dict)
    time_start: float = 0.0
    time_end: float = 0.0
    duration: float = 0.0


def compute(messages: List[DltMessage]) -> DltStatistics:
    """Return :class:`DltStatistics` for *messages*."""
    if not messages:
        return DltStatistics()

    stats = DltStatistics(total=len(messages))
    level_cnt: Counter = Counter()
    app_cnt:   Counter = Counter()
    ctx_cnt:   Counter = Counter()
    ecu_cnt:   Counter = Counter()
    app_ctx_cnt: Counter = Counter()
    err_app:   Counter = Counter()
    warn_app:  Counter = Counter()

    ts_vals = [m.timestamp for m in messages if m.timestamp > 0]
    if ts_vals:
        stats.time_start = min(ts_vals)
        stats.time_end   = max(ts_vals)
        stats.duration   = stats.time_end - stats.time_start

    for m in messages:
        level_cnt[m.level_str] += 1
        if m.app_id:
            app_cnt[m.app_id] += 1
        if m.ctx_id:
            ctx_cnt[m.ctx_id] += 1
        if m.ecu_id:
            ecu_cnt[m.ecu_id] += 1
        if m.app_id and m.ctx_id:
            app_ctx_cnt[(m.app_id, m.ctx_id)] += 1
        if m.is_error or m.is_fatal:
            err_app[m.app_id or "(unknown)"] += 1
        if m.is_warning:
            warn_app[m.app_id or "(unknown)"] += 1

    stats.by_level    = dict(level_cnt.most_common())
    stats.by_app      = dict(app_cnt.most_common(50))
    stats.by_ctx      = dict(ctx_cnt.most_common(50))
    stats.by_ecu      = dict(ecu_cnt.most_common())
    stats.by_app_ctx  = dict(app_ctx_cnt.most_common(100))
    stats.errors_by_app  = dict(err_app.most_common())
    stats.warnings_by_app = dict(warn_app.most_common())
    return stats
