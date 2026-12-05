#!/usr/bin/env python3
"""
Mouse fix for Battle Isle - The Andosia War (bitaw.exe).

Copyright (c) 2026 Algoritter. MIT License, see LICENSE.

In fullscreen the game adds the height of a Windows title bar and frame to every mouse
position (OnMouseMove at VA 0x558F60). Under Wine/Proton the fullscreen window has no
title bar, so the cursor stops before the top edge (software cursor) or clicks land
about 29 px too low (hardware cursor).

Two variants:

  1-byte (default)  Turns the conditional jump "jne" (0x75) into "jmp" (0xEB), so the game
                    never adds the shift. Tested and working under Wine/Proton. On a Windows
                    system whose fullscreen window keeps its title bar it would create an offset.

  --universal       Keeps the jump and replaces the 24-byte fullscreen branch with a call to
                    GetCursorPos, so the game reads the real screen position. Should be
                    correct with and without a title bar (Wine and Windows). Recommended:
                    confirmed in game under Wine/Proton (Windows untested); see UNIVERSAL-FIX.md.

Usage:
    python3 patch_bitaw.py [path/to/bitaw.exe]              # apply the 1-byte patch
    python3 patch_bitaw.py --universal [path/to/bitaw.exe]  # apply the universal patch
    python3 patch_bitaw.py --check [path/to/bitaw.exe]      # only report the state
    python3 patch_bitaw.py --restore [path/to/bitaw.exe]    # put the backup back

The script switches between the two variants directly (no --restore needed first).
Without a path, it looks for bitaw.exe in the current folder.
Before changing anything it saves the original as bitaw.exe.orig next to the exe
(only if that file does not exist yet). Only the Python standard library is used.
"""

import argparse
import hashlib
import re
import shutil
import subprocess
import sys
from pathlib import Path

ORIGINAL_SHA256 = "7a75733177181cf331c014d990182d349ce4e2b168a75068fe9d34db3a29e94f"
PATCHED_SHA256 = "ba38fc01f2b94313310e709a9c2ad8afae7f4014b3a7e74a7329ddf71c741806"
UNIVERSAL_SHA256 = "1f2d4ceef29ca4c796b3d5ddf241ed8211be4e4145a2bc053374c658db82e2a8"
KNOWN_OFFSET = 0x158393  # file offset of the jne byte

# Fullscreen branch of OnMouseMove (24 bytes directly after the jne):
#   mov ecx,[esp+0xc]; mov eax,[esp+0x18]; add esi,ebx; add ecx,edi; add eax,esi;
#   mov [esp+0xc],ecx; mov [esp+0x18],eax; jmp +0x12
BRANCH_ORIGINAL = bytes.fromhex("8b4c240c8b44241803f303cf03c6894c240c89442418eb12")
# Universal replacement:
#   lea eax,[esp+0x14]; push eax; call [GetCursorPos]; mov eax,[esp+0x14];
#   mov [esp+0xc],eax; jmp +0x15; nop; nop; nop
# GetCursorPos writes the POINT into the (unused) nFlags slot and the y slot; x is
# then copied into the local x slot. The exe has no relocations (fixed base 0x400000),
# so the absolute IAT address 0x5E4490 is safe.
BRANCH_UNIVERSAL = bytes.fromhex("8d44241450ff1590445e008b4424148944240ceb15909090")
assert len(BRANCH_ORIGINAL) == len(BRANCH_UNIVERSAL) == 24

# call isWindowed; test al,al; <jne/jmp> +0x18; <branch>
PREFIX = rb"\xe8....\x84\xc0"
PATTERNS = {
    "original": re.compile(PREFIX + b"\x75\x18" + re.escape(BRANCH_ORIGINAL), re.DOTALL),
    "patched": re.compile(PREFIX + b"\xeb\x18" + re.escape(BRANCH_ORIGINAL), re.DOTALL),
    "universal": re.compile(PREFIX + b"\x75\x18" + re.escape(BRANCH_UNIVERSAL), re.DOTALL),
}
JUMP_POS_IN_PATTERN = 7  # position of the jne/jmp byte inside the pattern

LABELS = {
    "original": "unpatched",
    "patched": "1-byte patch",
    "universal": "universal patch",
}


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def game_running() -> bool:
    """True if bitaw.exe or wineserver is running (Linux only; elsewhere: unknown → False)."""
    for name in ("bitaw.exe", "wineserver"):
        try:
            if subprocess.run(["pgrep", "-x", name], capture_output=True).returncode == 0:
                return True
        except FileNotFoundError:
            return False
    return False


def analyse(data: bytes):
    """Return (state, offset, known_hash).

    state: 'original', 'patched', 'universal' or 'unknown'; offset: file offset of the
    jne/jmp byte; known_hash: True if the whole file matches a known GOG build.
    """
    digest = sha256(data)
    for state, h in (("original", ORIGINAL_SHA256), ("patched", PATCHED_SHA256),
                     ("universal", UNIVERSAL_SHA256)):
        if digest == h:
            return state, KNOWN_OFFSET, True
    hits = [(state, m.start() + JUMP_POS_IN_PATTERN)
            for state, pat in PATTERNS.items() for m in pat.finditer(data)]
    if len(hits) == 1:
        return hits[0][0], hits[0][1], False
    return "unknown", None, False


def apply(data: bytearray, offset: int, state: str, target: str) -> None:
    """Bring the code spot from `state` to `target` in place."""
    branch = slice(offset + 2, offset + 2 + 24)
    # back to the original code first
    if state == "patched":
        data[offset] = 0x75
    elif state == "universal":
        data[branch] = BRANCH_ORIGINAL
    # then the requested variant
    if target == "patched":
        data[offset] = 0xEB
    elif target == "universal":
        data[branch] = BRANCH_UNIVERSAL


def main() -> int:
    ap = argparse.ArgumentParser(description="Mouse fix for Battle Isle - The Andosia War")
    ap.add_argument("exe", nargs="?", default="bitaw.exe", help="path to bitaw.exe")
    g = ap.add_mutually_exclusive_group()
    g.add_argument("--universal", action="store_true",
                   help="apply the universal GetCursorPos patch instead of the 1-byte patch")
    g.add_argument("--check", action="store_true", help="only show the state, change nothing")
    g.add_argument("--restore", action="store_true", help="restore bitaw.exe.orig")
    args = ap.parse_args()

    exe = Path(args.exe)
    if exe.is_dir():
        exe = exe / "bitaw.exe"
    if not exe.is_file():
        print(f"Error: {exe} not found.")
        return 1
    backup = exe.with_name(exe.name + ".orig")

    if not args.check and game_running():
        print("Error: the game (or wineserver) is still running. Close it first.")
        return 1

    if args.restore:
        if not backup.is_file():
            print(f"Error: no backup {backup} found.")
            return 1
        shutil.copy2(backup, exe)
        print(f"Restored {exe} from {backup} (SHA-256 {sha256(exe.read_bytes())}).")
        return 0

    data = bytearray(exe.read_bytes())
    state, offset, known = analyse(bytes(data))
    print(f"File:    {exe}")
    print(f"SHA-256: {sha256(bytes(data))}")

    if state == "unknown":
        print("State:   unknown version. The code spot was not found exactly once.")
        print("         Not changing anything. The game code differs and needs a new analysis.")
        return 2

    where = "known GOG build" if known else "unknown version, code spot found exactly once"
    print(f"State:   {LABELS[state]} ({where}, offset {offset:#x})")
    if args.check:
        print("         (--check: nothing changed)")
        return 0

    target = "universal" if args.universal else "patched"
    if state == target:
        print(f"         Already has the {LABELS[target]}. Nothing to do.")
        return 0

    if backup.exists():
        print(f"Backup:  {backup} exists already, leaving it as it is.")
    elif state == "original":
        shutil.copy2(exe, backup)
        print(f"Backup:  original saved as {backup}")
    else:
        print("Backup:  none found; the exe is already patched, so no original to save.")

    apply(data, offset, state, target)
    exe.write_bytes(bytes(data))

    check, check_offset, _ = analyse(exe.read_bytes())
    if check != target or check_offset != offset:
        print("Error: verification after patching failed. Restore with --restore.")
        return 3
    print(f"Done:    {LABELS[state]} -> {LABELS[target]}. New SHA-256: {sha256(exe.read_bytes())}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
