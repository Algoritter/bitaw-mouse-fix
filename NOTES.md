# bitaw.exe – mouse offset / top barrier analysis

Game: Battle Isle – The Andosia War (GOG), `bitaw.exe`, 2 209 792 bytes  
SHA-256: `7a75733177181cf331c014d990182d349ce4e2b168a75068fe9d34db3a29e94f`

## Tools and how to reproduce

The analysis used only `objdump` (GNU binutils) and Python. The dumps are **not** included in this
repository, because they contain the game code, but you can create them from your own copy:

```bash
objdump -d -M intel bitaw.exe > bitaw.asm          # full disassembly
objdump -x bitaw.exe > bitaw-headers.txt           # PE headers, sections, imports
strings -t x bitaw.exe > bitaw-strings-fileoffset.txt   # strings with file offset (hex)
```

`fs_extract.py` (in this repository) lists and extracts files from the game archives
`data/system.fs` and `data/update.fs` (read-only). It was used to check the cursor data below.

Address conversion (sections from `objdump -h`):

- `.code`: VA = file offset + 0x400C00
- `.rdata`: VA = file offset + 0x401800
- `.data`: VA = file offset + 0x401E00

## Result: where the shift comes from

### MFC message map (`.rdata`)

| Message | Handler |
|---|---|
| WM_MOUSEMOVE | `0x558F60` |
| WM_NCMOUSEMOVE | `0x559000` (in fullscreen it uses the screen coordinates unchanged, which confirms the title-bar model; see `UNIVERSAL-FIX.md`) |
| WM_MOUSEWHEEL | `0x558EE0` |
| WM_LBUTTONDOWN / UP | `0x5591D0` / `0x5591E0` |
| WM_RBUTTONDOWN | `0x559200` |
| WM_ACTIVATEAPP | `0x559250` |

The click handlers **ignore the coordinates**. They only call `0x477210(button, down)`.
The game uses the position last stored by `OnMouseMove` (globals `0x15F811C` = x, `0x15F8120` = y).

### `OnMouseMove` at `0x558F60`

```asm
558f6b  mov  esi, [GetSystemMetrics]
558f72  push 7            ; SM_CXDLGFRAME  -> edi
558f7e  push 8            ; SM_CYDLGFRAME  -> ebx
558f84  push 4            ; SM_CYCAPTION   -> esi
558f8c  call 0x48FAF0     ; returns ([0x66C13C] != 0)  = windowed mode?
558f93  jne  0x558FAD     ; windowed  -> only clamp to the screen (0x558F20)
                          ; fullscreen:
558f9d  add  esi, ebx     ;   esi = caption + frame
558f9f  add  ecx, edi     ;   x += SM_CXDLGFRAME
558fa1  add  eax, esi     ;   y += SM_CYCAPTION + SM_CYDLGFRAME
```

So **in fullscreen** the game adds frame + title bar height to the mouse position:

- x += 3
- y += 29 (with Wine's default metrics: caption 26 + frame 3)

This matches the client offset `(3,29)` that the Wine trace showed for the game window.

**Why:** the developers assumed that in fullscreen the game window keeps its title bar
at (0,0) and DirectDraw draws in screen coordinates. Client coordinates + caption/frame
would then give screen coordinates.

Under Wine, ddraw/wined3d switches the window to `WS_POPUP` for fullscreen
(the trace showed style `0x95080000`, client = `(0,0)-(3840,2160)`). The client area then **is**
the screen, and the extra addition is wrong.

**Symptoms explained:**

- Software cursor: the internal y never goes below 29, so the cursor stops before the top edge (the "barrier").
- Hardware cursor: the system draws the arrow at the real position, but the game acts 29 px lower (the offset).

### Flag `0x66C13C` (windowed mode)

It is set at `0x48FFF9` from a function parameter (`ebp`). The same parameter selects the
window-size code with `GetSystemMetrics` 7/8/16/17/4 at `0x48FB86`.

## Ruled out (data)

- `DATA\layout\cursors\Default\res`: default hotspot `0 0`, and the tip in `cur_default_0000.tga` really is at (0,0)
- Hardware cursors `...\Default\bw|color\default.cur`: hotspot (3,3), which matches the tip
- `update.fs` (patch overlay, 129 of 134 files replace files in `system.fs`) contains no cursor/mouse files

## The 1-byte patch (first fix, superseded)

Always use the "windowed" path (only clamp, no addition):

| VA | File offset | Original | Patch |
|---|---|---|---|
| `0x558F93` | `0x158393` | `75 18` (jne) | `EB 18` (jmp) |

This fixes Wine/Proton, but on a system where the fullscreen window keeps its title bar it would
create the offset. It was replaced by the **universal patch** (24 bytes, `GetCursorPos` instead of the
fixed addition), described in `UNIVERSAL-FIX.md`. `patch_bitaw.py` still offers the 1-byte variant
(without `--universal`).

## Status

Both patches were tested on 2026-12-05 under Wine/Proton (Heroic, Proton-Wineland 11.0 build 20261127, `PROTON_ENABLE_WAYLAND=1`, `WINE_D3D_CONFIG=renderer=vulkan`):

- 1-byte patch: hardware cursor exact.
- **Universal patch (recommended):** hardware **and** software cursor without barrier or offset.
- Windows: not yet tested.

| | SHA-256 |
|---|---|
| GOG original | `7a75733177181cf331c014d990182d349ce4e2b168a75068fe9d34db3a29e94f` |
| Universal patch | `1f2d4ceef29ca4c796b3d5ddf241ed8211be4e4145a2bc053374c658db82e2a8` |
| 1-byte patch | `ba38fc01f2b94313310e709a9c2ad8afae7f4014b3a7e74a7329ddf71c741806` |

## Re-applying the fix (after a GOG update, or for a new game version)

A GOG update or "Verify / repair" in the launcher puts the original exe back. These steps work for
people and for AI assistants alike. Follow them in order and do not skip the checks.

1. **Close the game.** On Linux, `pgrep -x bitaw.exe; pgrep -x wineserver` must print nothing.
   (Do not use `pgrep -f bitaw`: it matches its own command line.)
2. **Check which exe you have:** `python3 patch_bitaw.py --check "$GAME/bitaw.exe"`
   (or compare `sha256sum` with the table above).
   - **Universal or 1-byte patch:** already patched. If the mouse is still off, look elsewhere, for
     example whether the game switched the cursor type (`UseHwCursor` in
     `HKCU\Software\Bluebyte\BattleIsle-TAW-Full\Settings`).
   - **GOG original:** run `python3 patch_bitaw.py --universal "$GAME/bitaw.exe"`.
   - **Unknown version:** GOG shipped a new build. **Never copy an older patched exe over it**, because
     that would downgrade the game. Run `python3 patch_bitaw.py --universal "$GAME/bitaw.exe"`: it looks
     for the byte pattern
     `e8 ?? ?? ?? ?? 84 c0 75 18 8b 4c 24 0c 8b 44 24 18 03 f3 03 cf 03 c6 89 4c 24 0c 89 44 24 18 eb 12`
     (`call isWindowed; test al,al; jne; <fullscreen branch>`) and patches only if it occurs **exactly
     once**. If it reports "unknown version", the code has changed and needs a new analysis (see above).
3. **Verify:** compared with the original, only bytes inside the fullscreen branch may differ
   (for the GOG build: 23 bytes in `0x158395..0x1583AC`, checked with `cmp -l`). Then run
   `objdump -d -M intel --start-address=0x558f8c --stop-address=0x558fc3 bitaw.exe`
   and check that it shows `jne 0x558fad`, `call DWORD PTR ds:0x5e4490` and `jmp 0x558fbf`
   (addresses may differ in a new build).
4. **Test:** the cursor reaches the top edge, and clicks land exactly at the arrow tip.

Never share a patched or original `bitaw.exe`: it is the copyrighted game. Share the patcher instead.
