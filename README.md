# Battle Isle – The Andosia War: mouse fix

A small patch for the GOG version of *Battle Isle – The Andosia War* (`bitaw.exe`) that fixes the
mouse in fullscreen. Found and tested on Linux with Proton/Wine (Heroic Games Launcher, Wayland).
It should also be correct on Windows, but that has not been tested yet: **Windows testers welcome.**

This repository contains **no game files**. You need your own copy of the game.

## The problem

In fullscreen, the mouse is shifted by about 29 pixels:

- **Software cursor:** the cursor cannot reach the top edge of the screen (an invisible barrier).
- **Hardware cursor:** clicks land about 29 px below (and 3 px right of) the arrow tip.

## The cause

The game's mouse handler (`OnMouseMove` at VA `0x558F60`) assumes the fullscreen window still has a
Windows title bar and frame. In fullscreen it therefore adds `SM_CYCAPTION + SM_CYDLGFRAME` to y and
`SM_CXDLGFRAME` to x to turn window coordinates into screen coordinates.

Under Wine/Proton (and with some DirectDraw wrappers) the fullscreen window has **no** title bar.
The window coordinates already are screen coordinates, so the addition shifts every mouse position.
The full analysis, with the disassembly, is in [`NOTES.md`](NOTES.md).

## The fix

The **universal patch** (recommended) replaces that addition with a call to `GetCursorPos`, a Windows
function the game already imports. The game then reads the real mouse position on screen, which is
correct with **and** without a title bar. It changes 24 bytes in one place; windowed mode is untouched.
Details and reasoning: [`UNIVERSAL-FIX.md`](UNIVERSAL-FIX.md).

There is also an older **1-byte patch** (`jne` → `jmp`), which simply skips the addition. It works
under Wine/Proton, but on a Windows system whose fullscreen window keeps its title bar it would
*create* the offset. Prefer the universal patch.

| | Universal patch (recommended) | 1-byte patch |
|---|---|---|
| Changes | 24 bytes at file offset `0x158395` | 1 byte at file offset `0x158393` |
| Linux / Proton / Wine | ✅ tested, hardware and software cursor | ✅ tested |
| Windows | should work, not yet tested | only if your fullscreen window has no title bar |
| Patcher option | `--universal` | (default) |

---

## Before you patch: why you can trust it

You are about to run a script that changes a game executable, so you should be able to check it.

- **Read the patcher.** [`patch_bitaw.py`](patch_bitaw.py) is about 200 lines of plain Python, using only the
  standard library. It does not download anything, contact the network or touch any file other
  than the `bitaw.exe` you name and its backup `bitaw.exe.orig`.
- **The exact bytes are documented.** Both the original and the new bytes are written out in the
  script (`BRANCH_ORIGINAL`, `BRANCH_UNIVERSAL`) and, with the assembly, in [`UNIVERSAL-FIX.md`](UNIVERSAL-FIX.md).
- **It only patches what it recognises.** The patcher checks the file's SHA-256 against the known GOG
  build. For any other version it searches for the exact original code; it patches only if that code
  is found **exactly once**, and otherwise stops without changing anything.
- **It verifies its own work** after writing, and keeps the original as `bitaw.exe.orig`.

### Known SHA-256 checksums

| File | SHA-256 |
|---|---|
| GOG original `bitaw.exe` (2,209,792 bytes) | `7a75733177181cf331c014d990182d349ce4e2b168a75068fe9d34db3a29e94f` |
| With the universal patch | `1f2d4ceef29ca4c796b3d5ddf241ed8211be4e4145a2bc053374c658db82e2a8` |
| With the 1-byte patch | `ba38fc01f2b94313310e709a9c2ad8afae7f4014b3a7e74a7329ddf71c741806` |

### Checking the result yourself

After patching, compare the patched exe with the backup. Only bytes in `0x158395`–`0x1583AC` may differ
(23 of them; one byte happens to be the same in old and new code).

Linux:

```bash
sha256sum bitaw.exe bitaw.exe.orig
cmp -l bitaw.exe.orig bitaw.exe | wc -l     # should print 23
objdump -d -M intel --start-address=0x558f8c --stop-address=0x558fc3 bitaw.exe
```

The `objdump` output should show `jne 0x558fad`, `lea eax,[esp+0x14]`, `push eax`,
`call DWORD PTR ds:0x5e4490` (`GetCursorPos`) and `jmp 0x558fbf`.

Windows (Command Prompt, in the game folder):

```bat
certutil -hashfile bitaw.exe SHA256
fc /b bitaw.exe.orig bitaw.exe
```

---

## How to apply

You need Python 3. Close the game first.

**Linux** (adjust the path to where your game is installed; this is Heroic's default):

```bash
GAME="$HOME/Games/Heroic/Battle Isle - The Andosia War"
python3 patch_bitaw.py --universal "$GAME/bitaw.exe"
```

**Windows** (Command Prompt; adjust the path; if the game is under `Program Files`, run the Command
Prompt as administrator):

```bat
python patch_bitaw.py --universal "C:\GOG Games\Battle Isle - The Andosia War\bitaw.exe"
```

What the patcher does:

- **GOG original:** saves it as `bitaw.exe.orig` next to the exe, applies the patch and checks the result.
- **Already patched with the requested variant:** says so and changes nothing. With the other variant, it switches directly.
- **Unknown version:** patches only if the original code is found exactly once; otherwise it stops.
- On Linux it refuses to run while the game or Wine (`wineserver`) is still running.

Other options:

```bash
python3 patch_bitaw.py --check   "$GAME/bitaw.exe"   # only show the state, change nothing
python3 patch_bitaw.py --restore "$GAME/bitaw.exe"   # undo: copy bitaw.exe.orig back
python3 patch_bitaw.py           "$GAME/bitaw.exe"   # the older 1-byte variant instead
```

**After a GOG update or "Verify / repair" in your launcher**, the original exe comes back. Just run
the patcher with `--universal` again.

---

## Tested setup

- GOG version via Heroic Games Launcher on Linux (GNOME, Wayland)
- **Proton-Wineland 11.0 (build 20261127)**, set as the game's Wine/Proton version in Heroic
- **Environment variables** (Heroic: game settings → Advanced → Environment variables):

  | Variable | Value | Why |
  |---|---|---|
  | `PROTON_ENABLE_WAYLAND` | `1` | runs the game on the native Wine Wayland driver |
  | `WINE_D3D_CONFIG` | `renderer=vulkan` | with the default OpenGL renderer the screen stayed black |

- Fullscreen 1920x1080, Wine DPI 96
- Hardware cursor (`UseHwCursor=1`) and software cursor (`UseHwCursor=0`): both without barrier or offset

The cursor type is stored by the game in the registry under
`HKCU\Software\Bluebyte\BattleIsle-TAW-Full\Settings` (`UseHwCursor`).

**Windows testers:** if you try the universal patch on Windows, please report whether clicks land
exactly at the arrow tip and the top edge is reachable, with your Windows version and cursor setting.

---

## Files

| File | What it is |
|---|---|
| [`README.md`](README.md) | This file |
| [`LICENSE`](LICENSE) | MIT License for the files in this repository |
| [`patch_bitaw.py`](patch_bitaw.py) | The patcher |
| [`UNIVERSAL-FIX.md`](UNIVERSAL-FIX.md) | The universal patch: how the game handles the mouse, the stack layout, the new code, open questions, test plan |
| [`NOTES.md`](NOTES.md) | The full analysis: how the cause was found, what was ruled out, the 1-byte patch, and step-by-step instructions to re-apply the fix to a new game version |
| [`GOG-report.md`](GOG-report.md) | Bug report for GOG support / the GOG forum |
| [`fs_extract.py`](fs_extract.py) | Optional helper used during the analysis: lists and extracts files from the game archives `data/system.fs` and `data/update.fs` (read-only). Not needed for the fix. |

`fs_extract.py` usage: `python3 fs_extract.py <archive.fs> <regex> [output_dir]`. Without an output
folder it only lists matching files; the output folder must already exist. Example:

```bash
mkdir -p out
python3 fs_extract.py "$GAME/data/system.fs" 'layout\\cursors\\Default\\res$' out
```

## Credits

Developed with the help of [Claude Code](https://claude.com/claude-code).

## License

The patcher and documentation in this repository are released under the [MIT License](LICENSE).
This covers only the files in this repository, not the game: *Battle Isle – The Andosia War* and
`bitaw.exe` belong to their rights holders, and no game files are included here. The short excerpts of
the original disassembly in the write-ups are quoted only to explain the bug.

## Disclaimer

This is an unofficial fan fix, not affiliated with GOG or Blue Byte. It modifies your own copy of the
game; keep the backup (`bitaw.exe.orig`). Use at your own risk.
