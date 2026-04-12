"""Binary DLT file parser.

Implements the AUTOSAR DLT protocol (PRS_Dlt_00006 style).

Storage Header  (16 bytes)
  DLT\x01  seconds(LE u32)  microseconds(LE u32)  ecu_id(4 ASCII)

Standard Header (4 bytes minimum, big-endian for length/session/timestamp)
  HTYP MCNT LEN(2)
  [ECU_ID(4)]  [SESSION_ID(4)]  [TIMESTAMP(4)]

Extended Header (10 bytes, when HTYP.UEH set)
  MSIN NOAR APID(4) CTID(4)

Payload  (LEN - sizeof(std_hdr) bytes)
  Verbose:     N typed arguments
  Non-verbose: message_id(4) + raw bytes
"""
from __future__ import annotations

import struct
from typing import List, Optional, Tuple

from .dlt_message import DltMessage, LogLevel, MessageType

# ──────────────────────────────────────────────────────────────────────────────
# Constants
# ──────────────────────────────────────────────────────────────────────────────

STORAGE_PATTERN = b"DLT\x01"
STORAGE_HDR_SIZE = 16  # always 16 bytes

# Standard header HTYP bits
_UEH  = 0x01   # Use Extended Header
_MSBF = 0x02   # Most Significant Byte First (big-endian payload)
_WEID = 0x04   # With ECU ID
_WSID = 0x08   # With Session ID
_WTMS = 0x10   # With Timestamp

# TypeInfo bits for verbose arguments
_TI_BOOL = 0x0001
_TI_SINT = 0x0002
_TI_UINT = 0x0004
_TI_FLOA = 0x0008
_TI_ARAY = 0x0010
_TI_STRG = 0x0020
_TI_RAWD = 0x0040
_TI_VARI = 0x0080  # with variable name / unit
_TI_FIXP = 0x0100
_TI_STRU = 0x0400
_TI_TLEN_MASK = 0x000F_0000  # bits 16-19: string coding / type length nibble
# type-length nibble for SINT/UINT/FLOA (bits 11-14 in some specs, we use the
# actual bit layout from AUTOSAR PRS_Dlt_00139):
#   tlen field = (typeinfo >> 4) & 0x0F
#   0=>8bit 1=>16bit 2=>32bit 3=>64bit 4=>128bit
_TI_TLEN_SHIFT = 4

# String coding (bits 16-17 when STRG)
_STR_ASCII = 0x0000_0000
_STR_UTF8  = 0x0001_0000


# ──────────────────────────────────────────────────────────────────────────────
# Public API
# ──────────────────────────────────────────────────────────────────────────────

class DltParser:
    """Stateless parser – call :meth:`parse_file` or :meth:`parse_bytes`."""

    # ------------------------------------------------------------------
    def parse_file(
        self,
        filepath: str,
        progress_cb=None,
    ) -> List[DltMessage]:
        """Parse *filepath* and return a list of :class:`DltMessage`.

        *progress_cb(pct: float, count: int)* is called every 1000 messages.
        """
        with open(filepath, "rb") as fh:
            data = fh.read()
        return self.parse_bytes(data, progress_cb)

    # ------------------------------------------------------------------
    def parse_bytes(
        self,
        data: bytes,
        progress_cb=None,
    ) -> List[DltMessage]:
        messages: List[DltMessage] = []
        total = len(data)
        offset = 0
        idx = 0

        while offset < total - STORAGE_HDR_SIZE:
            # Fast-scan for next storage marker
            pos = data.find(STORAGE_PATTERN, offset)
            if pos == -1:
                break
            offset = pos

            msg, consumed = self._parse_one(data, offset, idx)
            if msg is not None:
                messages.append(msg)
                idx += 1
                if progress_cb and idx % 1000 == 0:
                    progress_cb(offset / total * 100.0, idx)
            # Always advance at least 4 bytes to avoid infinite loop
            offset += max(consumed, 4)

        if progress_cb:
            progress_cb(100.0, len(messages))
        return messages

    # ──────────────────────────────────────────────────────────────────
    # Internal helpers
    # ──────────────────────────────────────────────────────────────────

    def _parse_one(
        self, data: bytes, offset: int, idx: int
    ) -> Tuple[Optional[DltMessage], int]:
        """Parse one DLT message starting at *offset*.

        Returns ``(message, bytes_consumed)`` or ``(None, 4)`` on error.
        """
        start = offset

        # ── Storage header ───────────────────────────────────────────
        if data[offset : offset + 4] != STORAGE_PATTERN:
            return None, 4

        if offset + STORAGE_HDR_SIZE > len(data):
            return None, 4

        # Storage header uses little-endian for its own fields
        secs = struct.unpack_from("<I", data, offset + 4)[0]
        usecs = struct.unpack_from("<I", data, offset + 8)[0]
        storage_ecu = _decode_id(data, offset + 12)
        timestamp = secs + usecs / 1_000_000.0

        offset += STORAGE_HDR_SIZE
        std_hdr_start = offset

        # ── Standard header ──────────────────────────────────────────
        if offset + 4 > len(data):
            return None, 4

        htyp = data[offset]
        use_ext    = bool(htyp & _UEH)
        msb_first  = bool(htyp & _MSBF)
        with_eid   = bool(htyp & _WEID)
        with_sid   = bool(htyp & _WSID)
        with_tms   = bool(htyp & _WTMS)

        # Standard header fields are always big-endian (network order)
        mcnt = data[offset + 1]
        msg_len = struct.unpack_from(">H", data, offset + 2)[0]  # from std hdr start

        offset += 4

        ecu_id = storage_ecu
        session_id = 0
        rel_ts = 0.0

        if with_eid:
            if offset + 4 > len(data): return None, 4
            ecu_id = _decode_id(data, offset)
            offset += 4

        if with_sid:
            if offset + 4 > len(data): return None, 4
            session_id = struct.unpack_from(">I", data, offset)[0]
            offset += 4

        if with_tms:
            if offset + 4 > len(data): return None, 4
            rel_ts = struct.unpack_from(">I", data, offset)[0] * 0.0001  # 0.1ms → s
            offset += 4

        # ── Extended header ──────────────────────────────────────────
        app_id = ""
        ctx_id = ""
        msg_type = MessageType.UNKNOWN
        log_level = LogLevel.UNKNOWN
        is_verbose = False
        num_args = 0

        if use_ext:
            if offset + 10 > len(data): return None, 4

            msin = data[offset]
            is_verbose = bool(msin & 0x01)
            mstp = (msin >> 1) & 0x07   # message type
            mtin = (msin >> 4) & 0x0F   # message type info

            msg_type = MessageType(mstp) if 0 <= mstp <= 3 else MessageType.UNKNOWN
            if msg_type == MessageType.LOG:
                log_level = LogLevel(mtin) if 0 <= mtin <= 6 else LogLevel.UNKNOWN

            num_args = data[offset + 1]
            app_id = _decode_id(data, offset + 2)
            ctx_id = _decode_id(data, offset + 6)
            offset += 10

        # ── Payload ──────────────────────────────────────────────────
        payload_end = std_hdr_start + msg_len
        if payload_end > len(data):
            payload_end = len(data)

        raw_payload = data[offset:payload_end]

        if is_verbose and num_args > 0:
            payload_str = _parse_verbose_payload(raw_payload, msb_first, num_args)
        else:
            payload_str = _parse_nonverbose_payload(raw_payload)

        # Total bytes consumed = storage header + message length
        consumed = STORAGE_HDR_SIZE + msg_len

        msg = DltMessage(
            index=idx,
            timestamp=timestamp,
            rel_timestamp=rel_ts,
            ecu_id=ecu_id,
            app_id=app_id,
            ctx_id=ctx_id,
            session_id=session_id,
            msg_counter=mcnt,
            message_type=msg_type,
            log_level=log_level,
            is_verbose=is_verbose,
            payload=payload_str,
            raw_payload=raw_payload,
        )
        return msg, consumed


# ──────────────────────────────────────────────────────────────────────────────
# Payload decoders
# ──────────────────────────────────────────────────────────────────────────────

def _decode_id(data: bytes, offset: int) -> str:
    """Read 4-byte ASCII identifier, strip nulls."""
    try:
        return data[offset : offset + 4].rstrip(b"\x00").decode("ascii", errors="replace")
    except Exception:
        return ""


def _parse_nonverbose_payload(raw: bytes) -> str:
    """Non-verbose: 4-byte message ID + raw bytes (shown as hex or ASCII)."""
    if len(raw) < 4:
        return raw.hex() if raw else ""
    msg_id = struct.unpack_from("<I", raw, 0)[0]
    rest = raw[4:]
    # Try ASCII first
    text = _try_ascii(rest)
    if text:
        return f"[0x{msg_id:08X}] {text}"
    return f"[0x{msg_id:08X}] {rest.hex()}"


def _parse_verbose_payload(raw: bytes, msb_first: bool, num_args: int) -> str:
    """Parse verbose-mode typed arguments into a human-readable string."""
    endian = ">" if msb_first else "<"
    parts: List[str] = []
    offset = 0

    for _ in range(num_args):
        if offset + 4 > len(raw):
            break
        type_info = struct.unpack_from("<I", raw, offset)[0]
        offset += 4

        # Skip variable name + unit when VARI bit is set
        if type_info & _TI_VARI:
            for _ in range(2):  # name, then unit
                if offset + 2 > len(raw):
                    break
                field_len = struct.unpack_from("<H", raw, offset)[0]
                offset += 2 + field_len

        tlen_nibble = (type_info >> _TI_TLEN_SHIFT) & 0x0F

        try:
            if type_info & _TI_BOOL:
                if offset + 1 <= len(raw):
                    parts.append("true" if raw[offset] else "false")
                    offset += 1

            elif type_info & _TI_SINT:
                sz = _int_size(tlen_nibble)
                if offset + sz <= len(raw):
                    fmt = {1: "b", 2: "h", 4: "i", 8: "q"}.get(sz, "i")
                    val = struct.unpack_from(endian + fmt, raw, offset)[0]
                    parts.append(str(val))
                    offset += sz

            elif type_info & _TI_UINT:
                sz = _int_size(tlen_nibble)
                if offset + sz <= len(raw):
                    fmt = {1: "B", 2: "H", 4: "I", 8: "Q"}.get(sz, "I")
                    val = struct.unpack_from(endian + fmt, raw, offset)[0]
                    parts.append(str(val))
                    offset += sz

            elif type_info & _TI_FLOA:
                sz = 4 if tlen_nibble <= 2 else 8
                if offset + sz <= len(raw):
                    fmt = endian + ("f" if sz == 4 else "d")
                    val = struct.unpack_from(fmt, raw, offset)[0]
                    parts.append(f"{val:.6g}")
                    offset += sz

            elif type_info & _TI_STRG:
                if offset + 2 > len(raw):
                    break
                str_len = struct.unpack_from("<H", raw, offset)[0]
                offset += 2
                if offset + str_len > len(raw):
                    break
                coding = (type_info >> 16) & 0x03
                raw_str = raw[offset : offset + str_len]
                enc = "utf-8" if coding == 1 else "ascii"
                text = raw_str.rstrip(b"\x00").decode(enc, errors="replace")
                parts.append(text)
                offset += str_len

            elif type_info & _TI_RAWD:
                if offset + 2 > len(raw):
                    break
                raw_len = struct.unpack_from("<H", raw, offset)[0]
                offset += 2
                if offset + raw_len > len(raw):
                    break
                parts.append(raw[offset : offset + raw_len].hex())
                offset += raw_len

            else:
                # Unknown type – stop parsing this message
                break

        except struct.error:
            break

    return " ".join(parts)


def _int_size(tlen_nibble: int) -> int:
    return {0: 1, 1: 2, 2: 4, 3: 8, 4: 16}.get(tlen_nibble, 4)


def _try_ascii(data: bytes) -> str:
    """Return printable ASCII string from *data*, or empty string."""
    try:
        text = data.rstrip(b"\x00").decode("ascii")
        if all(c >= " " or c in "\t\n\r" for c in text):
            return text.strip()
    except (UnicodeDecodeError, ValueError):
        pass
    return ""
