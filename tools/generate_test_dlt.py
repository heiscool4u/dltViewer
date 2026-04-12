#!/usr/bin/env python3
"""Generate a synthetic DLT file for testing dltViewer.

Creates a file with a realistic mixture of log levels, app IDs, and payloads
including some deliberate error/warning patterns.

Usage
-----
    python tools/generate_test_dlt.py [output.dlt]
    python tools/generate_test_dlt.py          # → test_sample.dlt
"""
import os
import random
import struct
import sys
import time

OUTFILE = sys.argv[1] if len(sys.argv) > 1 else "test_sample.dlt"

# ──────────────────────────────────────────────────────────────────────────────
# DLT binary builder helpers
# ──────────────────────────────────────────────────────────────────────────────

DLT_STORAGE_PATTERN = b"DLT\x01"

def _pad4(s: str) -> bytes:
    """Return 4-byte zero-padded ASCII field."""
    return s[:4].encode("ascii").ljust(4, b"\x00")


def _build_verbose_string_arg(text: str) -> bytes:
    """Single string argument for verbose payload."""
    encoded = text.encode("ascii", errors="replace") + b"\x00"
    type_info = 0x0020  # STRG | ASCII
    return struct.pack("<IH", type_info, len(encoded)) + encoded


def _build_message(
    ts: float,
    ecu: str,
    app: str,
    ctx: str,
    log_level: int,  # 0-6
    payload_text: str,
    session_id: int = 1,
    msg_counter: int = 0,
) -> bytes:
    """Build a complete DLT storage+standard+extended+payload message."""
    # ── Payload ──────────────────────────────────────────────────────
    payload_bytes = _build_verbose_string_arg(payload_text)

    # ── Extended header (10 bytes) ───────────────────────────────────
    # MSIN: verb=1 (bit0), MSTP=LOG (bits1-3 = 0), MTIN=log_level (bits4-7)
    msin = 0x01 | ((log_level & 0x0F) << 4)
    ext_hdr = bytes([msin, 1]) + _pad4(app) + _pad4(ctx)  # NOAR=1

    # ── Standard header ──────────────────────────────────────────────
    # HTYP: UEH=1 MSBF=0 WEID=1 WSID=1 WTMS=1 VER=1
    htyp = 0x01 | 0x04 | 0x08 | 0x10 | (1 << 5)
    mcnt = msg_counter & 0xFF
    relative_ts = int(ts * 10000) & 0xFFFFFFFF  # 0.1ms units

    std_body = _pad4(ecu) + struct.pack(">II", session_id, relative_ts)
    std_len = 4 + len(std_body) + len(ext_hdr) + len(payload_bytes)  # includes 4-byte header itself
    std_hdr = bytes([htyp, mcnt]) + struct.pack(">H", std_len) + std_body

    # ── Storage header (16 bytes) ─────────────────────────────────────
    secs  = int(ts)
    usecs = int((ts - secs) * 1_000_000)
    storage_hdr = DLT_STORAGE_PATTERN + struct.pack("<II", secs, usecs) + _pad4(ecu)

    return storage_hdr + std_hdr + ext_hdr + payload_bytes


# ──────────────────────────────────────────────────────────────────────────────
# Scenario data
# ──────────────────────────────────────────────────────────────────────────────

APPS = ["DCU1", "CANM", "DIAG", "NETW", "PWRM", "SECU"]
CTXS = ["INIT", "MAIN", "COMM", "DIAG", "EVNT", "ERRO"]

INFO_MSGS = [
    "System boot completed successfully",
    "CAN bus initialized on channel {ch}",
    "Network interface {iface} up, IP={ip}",
    "Diagnostic session started, mode={mode}",
    "ECU software version {ver} loaded",
    "Heartbeat OK – uptime {uptime}s",
    "Memory usage: {pct}%",
    "Thread '{name}' started",
    "Configuration loaded from NVM",
    "Ready to receive vehicle signals",
]

WARN_MSGS = [
    "CAN Tx queue overflow on channel {ch} – {n} frames dropped",
    "NVM write latency high: {ms}ms (threshold 50ms)",
    "CPU temperature {temp}°C approaching limit",
    "Retry {n}/3 for diagnostic request 0x{sid:02X}",
    "Buffer {buf} at {pct}% capacity",
    "Watchdog not fed for {ms}ms",
    "Signal {sig} out of range: {val}",
]

ERROR_MSGS = [
    "CAN bus error frame received on channel {ch}: code=0x{code:04X}",
    "NVM checksum mismatch at address 0x{addr:04X}",
    "Timeout waiting for response from ECU {ecu}",
    "Stack overflow in task '{task}'",
    "Invalid diagnostic request: service=0x{sid:02X}",
    "Hardware fault: sensor {sensor} read failed",
    "Authentication failed for session {sid}",
]

FATAL_MSGS = [
    "ASSERTION FAILED: {file}:{line} – {cond}",
    "Unhandled exception in task '{task}' – restarting",
    "Critical memory corruption detected",
    "Watchdog timeout – performing emergency reset",
]


def _rand_info(rng: random.Random) -> str:
    tpl = rng.choice(INFO_MSGS)
    return tpl.format(
        ch=rng.randint(0, 3), iface=f"eth{rng.randint(0,1)}",
        ip=f"192.168.{rng.randint(0,2)}.{rng.randint(1,254)}",
        mode=rng.choice(["DEFAULT", "EXTENDED", "PROGRAMMING"]),
        ver=f"{rng.randint(1,5)}.{rng.randint(0,9)}.{rng.randint(0,9)}",
        uptime=rng.randint(0, 3600), pct=rng.randint(5, 85),
        name=rng.choice(["CanRx", "Diag", "NetMgr", "PwrCtrl"]),
    )


def _rand_warn(rng: random.Random) -> str:
    tpl = rng.choice(WARN_MSGS)
    return tpl.format(
        ch=rng.randint(0, 3), n=rng.randint(1, 20), ms=rng.randint(50, 500),
        temp=rng.randint(80, 99), buf=f"BUF_{rng.randint(0,3)}",
        pct=rng.randint(75, 99), sid=rng.randint(0x10, 0x2F),
        sig=f"VehicleSpeed_{rng.randint(0,3)}", val=rng.randint(200, 500),
    )


def _rand_error(rng: random.Random) -> str:
    tpl = rng.choice(ERROR_MSGS)
    return tpl.format(
        ch=rng.randint(0, 3), code=rng.randint(0, 0xFFFF),
        addr=rng.randint(0, 0xFFFF), ecu=rng.choice(["BCM", "TCU", "ADAS"]),
        task=rng.choice(["CanRx", "DiagTask", "NetMgr"]),
        sid=rng.randint(0x10, 0x2F), sensor=f"SNS_{rng.randint(0,7)}",
    )


def _rand_fatal(rng: random.Random) -> str:
    tpl = rng.choice(FATAL_MSGS)
    return tpl.format(
        file=rng.choice(["can_drv.c", "nvm.c", "diag.c", "netmgr.c"]),
        line=rng.randint(100, 999),
        cond=rng.choice(["ptr != NULL", "len < MAX_BUF", "idx < N_TASKS"]),
        task=rng.choice(["CanRx", "DiagTask", "NetMgr"]),
    )


# ──────────────────────────────────────────────────────────────────────────────
# Generator
# ──────────────────────────────────────────────────────────────────────────────

def generate(path: str, n_messages: int = 5000, seed: int = 42) -> None:
    rng = random.Random(seed)
    base_ts = time.time() - 3600  # 1 hour ago

    messages_bytes = []
    counter = 0
    ts = base_ts

    # Log level codes: 4=INFO 3=WARN 2=ERROR 1=FATAL 5=DEBUG
    LEVEL_INFO  = 4
    LEVEL_WARN  = 3
    LEVEL_ERROR = 2
    LEVEL_FATAL = 1
    LEVEL_DEBUG = 5

    for i in range(n_messages):
        ts += rng.uniform(0.001, 0.05)  # 1-50ms between messages
        app = rng.choice(APPS)
        ctx = rng.choice(CTXS)
        ecu = "DCU"

        # Weighted level selection
        r = rng.random()
        if r < 0.003:        # 0.3% FATAL
            level = LEVEL_FATAL
            payload = _rand_fatal(rng)
            # inject 5 errors before fatal
            for _ in range(rng.randint(3, 5)):
                ts += rng.uniform(0.001, 0.01)
                pre = _build_message(ts, ecu, app, ctx, LEVEL_ERROR, _rand_error(rng), msg_counter=counter)
                messages_bytes.append(pre)
                counter += 1
        elif r < 0.05:       # ~5% ERROR
            level = LEVEL_ERROR
            payload = _rand_error(rng)
        elif r < 0.15:       # ~10% WARN
            level = LEVEL_WARN
            payload = _rand_warn(rng)
        elif r < 0.25:       # ~10% DEBUG
            level = LEVEL_DEBUG
            payload = f"[DBG] {rng.choice(['tick', 'msg_rx', 'timer_cb', 'state_chg'])} cnt={i}"
        else:                # ~75% INFO
            level = LEVEL_INFO
            payload = _rand_info(rng)

        msg = _build_message(ts, ecu, app, ctx, level, payload, msg_counter=counter)
        messages_bytes.append(msg)
        counter += 1

    with open(path, "wb") as fh:
        for blob in messages_bytes:
            fh.write(blob)

    total = len(messages_bytes)
    print(f"Generated {total:,} messages → {path}  ({os.path.getsize(path) // 1024} KB)")


if __name__ == "__main__":
    generate(OUTFILE)
    print(f"\nRun:  python main.py {OUTFILE}")
