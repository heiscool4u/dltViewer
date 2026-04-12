"""DLT message data model."""
from __future__ import annotations
from dataclasses import dataclass, field
from enum import IntEnum
from typing import Optional


class MessageType(IntEnum):
    LOG = 0
    APP_TRACE = 1
    NW_TRACE = 2
    CONTROL = 3
    UNKNOWN = -1


class LogLevel(IntEnum):
    DEFAULT = 0
    FATAL = 1
    ERROR = 2
    WARN = 3
    INFO = 4
    DEBUG = 5
    VERBOSE = 6
    UNKNOWN = -1

    @property
    def display_name(self) -> str:
        return self.name

    @property
    def short_name(self) -> str:
        return {
            LogLevel.FATAL:   "FATL",
            LogLevel.ERROR:   "ERRO",
            LogLevel.WARN:    "WARN",
            LogLevel.INFO:    "INFO",
            LogLevel.DEBUG:   "DEBG",
            LogLevel.VERBOSE: "VERB",
            LogLevel.DEFAULT: "DFLT",
            LogLevel.UNKNOWN: "????",
        }.get(self, "????")


# Map MSTP (bits 1-3 of MSIN) + MTIN for non-LOG types
_TRACE_TYPE_NAMES = {1: "VARIABLE", 2: "FUNC_IN", 3: "FUNC_OUT", 4: "STATE", 5: "VFB"}
_NW_TYPE_NAMES    = {1: "IPC", 2: "CAN", 3: "FLEXRAY", 4: "MOST", 5: "ETH", 6: "SOMEIP"}
_CTRL_TYPE_NAMES  = {1: "REQUEST", 2: "RESPONSE", 3: "TIME"}


@dataclass
class DltMessage:
    index: int
    # Absolute wall-clock time from storage header (seconds since epoch)
    timestamp: float
    # Relative timestamp from standard header (seconds, 0.1 ms units / 10000)
    rel_timestamp: float
    ecu_id: str
    app_id: str
    ctx_id: str
    session_id: int
    msg_counter: int
    message_type: MessageType
    log_level: LogLevel
    is_verbose: bool
    payload: str
    # Raw bytes kept for hex-dump view; excluded from repr for brevity
    raw_payload: bytes = field(default=b"", repr=False)

    # ------------------------------------------------------------------ #
    # Computed helpers                                                      #
    # ------------------------------------------------------------------ #

    @property
    def level_str(self) -> str:
        """Short level string shown in the Type column."""
        if self.message_type == MessageType.LOG:
            return self.log_level.short_name
        if self.message_type == MessageType.APP_TRACE:
            return "TRCE"
        if self.message_type == MessageType.NW_TRACE:
            return "NWTC"
        if self.message_type == MessageType.CONTROL:
            return "CTRL"
        return "????"

    @property
    def is_error(self) -> bool:
        return (self.message_type == MessageType.LOG and
                self.log_level in (LogLevel.ERROR, LogLevel.FATAL))

    @property
    def is_warning(self) -> bool:
        return (self.message_type == MessageType.LOG and
                self.log_level == LogLevel.WARN)

    @property
    def is_fatal(self) -> bool:
        return (self.message_type == MessageType.LOG and
                self.log_level == LogLevel.FATAL)

    def matches(self, query: str, case_sensitive: bool = False) -> bool:
        """Return True when any field contains *query*."""
        if not query:
            return True
        if not case_sensitive:
            q = query.lower()
            return (q in self.ecu_id.lower()
                    or q in self.app_id.lower()
                    or q in self.ctx_id.lower()
                    or q in self.payload.lower()
                    or q in self.level_str.lower())
        return (query in self.ecu_id
                or query in self.app_id
                or query in self.ctx_id
                or query in self.payload
                or query in self.level_str)
