"""Allowlisted readback and the tested temporary ambient settings."""

import ctypes as C
import hashlib
import re
import threading
import time
from contextlib import contextmanager, nullcontext
from pathlib import Path

import hid

from mixer import ROOM

READS = (0x68, 0x45, 0x5C, 0x62, 0x67, 0x49, 0x51)
FIRMWARE = bytes.fromhex("51000303000003000602000303")
ready = threading.Event()
confirmed_gain = None


@contextmanager
def control():
    devices = [
        x
        for x in hid.enumerate(0xECB, 0x2088)
        if (x["interface_number"], x["usage_page"], x["usage"]) == (5, 0xFF13, 1)
    ]
    if len(devices) != 1:
        raise RuntimeError("Need one 2088 dongle with MI_05 FF13")
    d = hid.device()
    d.open_path(devices[0]["path"])
    try:
        # Match the exact single-field byte reports in this Windows descriptor.
        desc = bytes(d.get_report_descriptor())
        sizes = {
            r[0]: n[0]
            for r, n in re.findall(
                rb"\x85(.)\x09\x00\x15\x00\x26\xff\x00\x75\x08\x95(.)\xb1\x02",
                desc,
                re.S,
            )
        }
        if any(sizes.get(r) != (12 if r == 0x51 else 1) for r in READS):
            raise RuntimeError("Unexpected report layout")
        if sizes.get(0x46) != 1 or sizes.get(0x5D) != 1:
            raise RuntimeError("Unexpected setter layout")
        yield d, devices[0]
    finally:
        d.close()


def read(d, r):
    if r not in READS:
        raise ValueError(r)
    n = 13 if r == 0x51 else 2
    raw = bytes(d.get_feature_report(r, 64))
    if len(raw) < n or raw[0] != r:
        raise IOError(f"Invalid {r:02x} reply {raw.hex()}")
    return raw[:n]


DLL = Path("C:/Program Files/JBL/QuantumENGINE/AirohaHidCoreLib.dll")
HASH = "58f932148d1c2e50ae4140bc404132425e8f8df5d44967324fd0e63b8f2008f4"
I, S, P = C.c_int, C.c_short, C.c_char_p


class Result(C.Structure):
    _fields_ = [
        ("msg", I),
        ("status", I),
        ("a", C.c_double),
        ("b", C.c_double),
        ("data", C.c_ubyte * 1024),
        ("handle", I),
    ]


Log = C.WINFUNCTYPE(None, I, P, I)
Callback = C.WINFUNCTYPE(None, Result)


class Init(C.Structure):
    _fields_ = [
        ("vid", S),
        ("pid", S),
        ("connected", I),
        ("target", I),
        ("log", Log),
        ("result", Callback),
        ("serial", P),
        ("path", P),
        ("reconnect", I),
    ]


@Log
def log(level, line, h):
    # Keep only the acknowledged gain. Never store SDK logs or identifiers.
    global confirmed_gain
    if line and b"SetAncPassThruGainCmd" in line and b"respParser()" in line:
        match = re.search(rb"packet: 0x80055B0800060E000F([a-f0-9]{4})0000", line, re.I)
        if match:
            confirmed_gain = (
                int.from_bytes(
                    bytes.fromhex(match[1].decode("ascii")), "little", signed=True
                )
                / 100
            )


@Callback
def result(r):
    if r.msg == 1003 and r.status == 0:
        ready.set()


class Settings(C.Structure):
    _fields_ = [("mode", I), ("option", I), ("anc", C.c_double), ("room", C.c_double)]


def check_sdk():
    if not DLL.is_file():
        raise RuntimeError("QuantumENGINE library missing")
    if hashlib.sha256(DLL.read_bytes()).hexdigest() != HASH:
        raise RuntimeError("Unverified QuantumENGINE library")
    if (C.sizeof(Init), C.sizeof(Result), C.sizeof(Settings)) != (56, 1056, 24):
        raise RuntimeError("Unsupported Windows ABI")


@contextmanager
def connection(x):
    check_sdk()
    api = C.WinDLL(str(DLL))
    api.InitializeAirohaSDKEx.argtypes = [Init]
    api.InitializeAirohaSDKEx.restype = I
    p = Init(
        0xECB, 0x2088, 2, 0, log, result, x["serial_number"].encode(), x["path"], 0
    )
    h = api.InitializeAirohaSDKEx(p)

    if not 0 <= h < 32768:
        raise RuntimeError("JBL SDK initialization failed")
    try:
        time.sleep(1)
        yield api, h
    finally:
        api.CloseAirohaSDKByHandleEx.argtypes = [S]
        api.CloseAirohaSDKByHandleEx.restype = None
        api.CloseAirohaSDKByHandleEx(h)


def eligible(d, mode, outputs_ready, report):
    if read(d, 0x68)[1] != 1 or read(d, 0x51) != FIRMWARE:
        report("Check connection and firmware")
    elif read(d, 0x45)[1] != mode:
        report("Check headset mode")
    elif read(d, 0x67)[1] not in (0, 1):
        report("Unknown microphone state")
    elif read(d, 0x5C)[1] != 0:
        report("Turn off sidetone")
    elif not outputs_ready():
        report("Check Game and Chat outputs")
    else:
        return True
    return False


def activate(
    d,
    x,
    expected,
    outputs_ready,
    enabled,
    report,
    gain=-1,
    on_active=None,
    retune=False,
):
    global confirmed_gain
    if gain not in ROOM or (retune and expected != 2):
        raise ValueError("Unsupported ambient setting")
    if expected not in (0, 2) or not enabled():
        return
    if not eligible(d, expected, outputs_ready, report):
        return
    report("Preparing ambient mode")
    with connection(x) as (api, h):
        if not enabled():
            report("Activation canceled")
            return
        if not eligible(d, expected, outputs_ready, report):
            return
        fn = api.SetAncSettingsEx
        fn.argtypes = [S, Settings, C.c_ubyte]
        fn.restype = None
        if expected == 2 and not retune:
            # The physical button already enabled stock TalkThru.
            turn_off(d, x, (api, h))
            time.sleep(0.16)
        if not enabled():
            report("Activation canceled")
            return
        if not eligible(d, 2 if retune else 0, outputs_ready, report):
            return
        ready.clear()
        confirmed_gain = None
        fn(h, Settings(4, 0, 0, gain), 0)
        active = False
        for i in range(42):
            time.sleep(0.2)
            mode = read(d, 0x45)[1]
            if mode == 2 and not active:
                active = True
                report("Ambient mode detected")
                if on_active:
                    on_active()
            if mode == 1 or (active and mode != 2):
                break
            if active and ready.is_set() and i >= 3:
                break
        if mode == 2:
            report(
                "Ambient active"
                if ready.is_set() and confirmed_gain == gain
                else "Mode 02 detected; gain unconfirmed"
            )
            return True
        else:
            report("ANC" if mode == 1 else "Off")


def turn_off(d, x, session=None):
    if read(d, 0x68)[1] != 1 or read(d, 0x51) != FIRMWARE or read(d, 0x45)[1] != 2:
        raise RuntimeError("No matching active TalkThru mode")
    if read(d, 0x67)[1] == 1:
        # The HID Off request can leave mode 02 active during microphone use.
        with nullcontext(session) if session else connection(x) as (api, h):
            if (
                read(d, 0x68)[1] != 1
                or read(d, 0x51) != FIRMWARE
                or read(d, 0x45)[1] != 2
            ):
                raise RuntimeError("Headset state changed")
            fn = api.SetAncSettingsEx
            fn.argtypes = [S, Settings, C.c_ubyte]
            fn.restype = None
            ready.clear()
            fn(h, Settings(0, 0, 0, -1), 0)
            ready.wait(8)
    elif d.send_feature_report(bytes([0x46, 0])) < 2:
        raise IOError("Incomplete transfer")
    for _ in range(15):
        time.sleep(0.08)
        mode = read(d, 0x45)[1]
        if mode == 0:
            return
        if mode == 1:
            break
    raise RuntimeError("Off not confirmed; check headset")


def new_press(previous, event, current):
    return previous in (0, 1) and event[:2] == bytes((2, 2)) and current == 2
