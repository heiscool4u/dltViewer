"""Search and filter engine.

Given the master message list and a set of filter criteria, returns
a list of indices that should be visible in the table.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import FrozenSet, List, Optional, Set

from src.core.dlt_message import DltMessage, LogLevel, MessageType


@dataclass
class FilterCriteria:
    # Text search
    query: str = ""
    regex: bool = False
    case_sensitive: bool = False

    # Level checkboxes – empty set means "show all"
    levels: Set[str] = field(default_factory=set)  # e.g. {"ERRO", "WARN"}

    # App / Ctx / ECU – empty string means "any"
    app_id: str = ""
    ctx_id: str = ""
    ecu_id: str = ""

    # Time range (0 means unconstrained)
    ts_from: float = 0.0
    ts_to:   float = 0.0

    @property
    def is_empty(self) -> bool:
        return (not self.query
                and not self.levels
                and not self.app_id
                and not self.ctx_id
                and not self.ecu_id
                and self.ts_from == 0.0
                and self.ts_to == 0.0)


def apply_filter(
    messages: List[DltMessage],
    criteria: FilterCriteria,
) -> List[int]:
    """Return a list of indices (into *messages*) that satisfy *criteria*.

    If criteria is empty, returns the full range.
    """
    if criteria.is_empty:
        return list(range(len(messages)))

    # Pre-compile regex once
    pattern: Optional[re.Pattern] = None
    if criteria.query and criteria.regex:
        flags = 0 if criteria.case_sensitive else re.IGNORECASE
        try:
            pattern = re.compile(criteria.query, flags)
        except re.error:
            pattern = None  # bad regex → treat as plain text

    result: List[int] = []
    for i, msg in enumerate(messages):
        if not _passes(msg, criteria, pattern):
            continue
        result.append(i)
    return result


def _passes(
    msg: DltMessage,
    c: FilterCriteria,
    pattern: Optional[re.Pattern],
) -> bool:
    # ── Log level filter ─────────────────────────────────────────────
    if c.levels and msg.level_str not in c.levels:
        return False

    # ── App / Ctx / ECU filter ───────────────────────────────────────
    if c.app_id:
        if not _icontains(msg.app_id, c.app_id, c.case_sensitive):
            return False
    if c.ctx_id:
        if not _icontains(msg.ctx_id, c.ctx_id, c.case_sensitive):
            return False
    if c.ecu_id:
        if not _icontains(msg.ecu_id, c.ecu_id, c.case_sensitive):
            return False

    # ── Time range ───────────────────────────────────────────────────
    if c.ts_from > 0 and msg.timestamp < c.ts_from:
        return False
    if c.ts_to > 0 and msg.timestamp > c.ts_to:
        return False

    # ── Text search ──────────────────────────────────────────────────
    if c.query:
        if pattern:
            # regex search across all text fields
            haystack = f"{msg.ecu_id} {msg.app_id} {msg.ctx_id} {msg.payload}"
            if not pattern.search(haystack):
                return False
        else:
            if not msg.matches(c.query, c.case_sensitive):
                return False

    return True


def _icontains(text: str, query: str, case_sensitive: bool) -> bool:
    if case_sensitive:
        return query in text
    return query.lower() in text.lower()
