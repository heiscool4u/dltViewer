"""Error-pattern detection and timeline building.

Provides:
  - :class:`ErrorPattern`  – a recurring error / warning message
  - :func:`detect_patterns` – find repeated payload patterns in errors
  - :func:`build_timeline`  – bucket error/warning counts into time slots
  - :func:`find_crash_sequences` – look for FATAL → reboot patterns
"""
from __future__ import annotations

import re
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from typing import Dict, List, Tuple

from src.core.dlt_message import DltMessage, LogLevel, MessageType


# ──────────────────────────────────────────────────────────────────────────────
# Data classes
# ──────────────────────────────────────────────────────────────────────────────

@dataclass
class ErrorPattern:
    signature: str           # canonical payload (numbers normalised)
    count: int
    level: str               # "ERROR", "WARN", "FATAL"
    app_ids: List[str]       # distinct app IDs that produced this
    ctx_ids: List[str]
    first_ts: float
    last_ts: float
    sample_indices: List[int]  # up to 5 message indices for quick navigation


@dataclass
class TimelineBucket:
    """One time-bucket in the error timeline."""
    t_start: float    # seconds (relative or absolute)
    t_end: float
    errors: int = 0
    warnings: int = 0
    fatals: int = 0

    @property
    def total(self) -> int:
        return self.errors + self.warnings + self.fatals


@dataclass
class CrashSequence:
    fatal_index: int
    fatal_ts: float
    fatal_msg: str
    app_id: str
    preceding: List[int]   # up to 10 message indices before fatal
    following: List[int]   # up to 5 message indices after fatal


# ──────────────────────────────────────────────────────────────────────────────
# Public API
# ──────────────────────────────────────────────────────────────────────────────

_NUM_RE = re.compile(r"\b\d+\b")
_HEX_RE = re.compile(r"\b0x[0-9a-fA-F]+\b")
_ADDR_RE = re.compile(r"\b[0-9a-fA-F]{6,}\b")


def _normalise(payload: str) -> str:
    """Strip numbers / addresses so similar messages collapse to one pattern."""
    s = _HEX_RE.sub("<hex>", payload)
    s = _NUM_RE.sub("<N>", s)
    return s.strip()


def detect_patterns(
    messages: List[DltMessage],
    min_count: int = 2,
) -> List[ErrorPattern]:
    """Return error/warning patterns that appear at least *min_count* times."""
    buckets: Dict[str, List[DltMessage]] = defaultdict(list)

    for m in messages:
        if m.message_type != MessageType.LOG:
            continue
        if m.log_level not in (LogLevel.FATAL, LogLevel.ERROR, LogLevel.WARN):
            continue
        sig = _normalise(m.payload)
        if sig:
            buckets[sig].append(m)

    patterns: List[ErrorPattern] = []
    for sig, msgs in buckets.items():
        if len(msgs) < min_count:
            continue
        level = "FATAL" if any(m.is_fatal for m in msgs) else (
                "ERROR" if any(m.is_error for m in msgs) else "WARN")
        patterns.append(ErrorPattern(
            signature=sig,
            count=len(msgs),
            level=level,
            app_ids=list(dict.fromkeys(m.app_id for m in msgs if m.app_id)),
            ctx_ids=list(dict.fromkeys(m.ctx_id for m in msgs if m.ctx_id)),
            first_ts=msgs[0].timestamp,
            last_ts=msgs[-1].timestamp,
            sample_indices=[m.index for m in msgs[:5]],
        ))

    patterns.sort(key=lambda p: p.count, reverse=True)
    return patterns


def build_timeline(
    messages: List[DltMessage],
    num_buckets: int = 60,
) -> List[TimelineBucket]:
    """Divide time range into *num_buckets* and count errors per bucket."""
    if not messages:
        return []

    ts_list = [m.timestamp for m in messages if m.timestamp > 0]
    if not ts_list:
        return []

    t_min, t_max = min(ts_list), max(ts_list)
    duration = t_max - t_min
    if duration < 1e-6:
        duration = 1.0

    bucket_size = duration / num_buckets
    buckets = [
        TimelineBucket(t_start=t_min + i * bucket_size,
                       t_end=t_min + (i + 1) * bucket_size)
        for i in range(num_buckets)
    ]

    for m in messages:
        if m.message_type != MessageType.LOG:
            continue
        if m.log_level not in (LogLevel.FATAL, LogLevel.ERROR, LogLevel.WARN):
            continue
        t = m.timestamp
        if t <= 0:
            continue
        idx = min(int((t - t_min) / bucket_size), num_buckets - 1)
        if m.is_fatal:
            buckets[idx].fatals += 1
        elif m.is_error:
            buckets[idx].errors += 1
        elif m.is_warning:
            buckets[idx].warnings += 1

    return buckets


def find_crash_sequences(
    messages: List[DltMessage],
    context_before: int = 10,
    context_after: int = 5,
) -> List[CrashSequence]:
    """Find FATAL messages and return surrounding context."""
    sequences: List[CrashSequence] = []
    for i, m in enumerate(messages):
        if not m.is_fatal:
            continue
        pre  = [messages[j].index for j in range(max(0, i - context_before), i)]
        post = [messages[j].index for j in range(i + 1, min(len(messages), i + context_after + 1))]
        sequences.append(CrashSequence(
            fatal_index=m.index,
            fatal_ts=m.timestamp,
            fatal_msg=m.payload,
            app_id=m.app_id,
            preceding=pre,
            following=post,
        ))
    return sequences
