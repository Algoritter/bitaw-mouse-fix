# Universal mouse fix (Linux/Wine **and** Windows)

Status (2026-12-05): **implemented in `patch_bitaw.py --universal` and confirmed working in game under Wine/Proton.** Windows test still open.  
- Bytes checked with `objdump` (matches section 4 exactly; `jmp 0x558fbf` correct). 23 of the 24 bytes differ (`0x158397` is `24` in both).
- PE has relocations stripped and a fixed ImageBase `0x400000`, so the absolute IAT address `0x5E4490` in the new code is safe.
- Universal-patched SHA-256: `1f2d4ceef29ca4c796b3d5ddf241ed8211be4e4145a2bc053374c658db82e2a8`.
- Patcher tested on copies: original ↔ 1-byte ↔ universal in every direction, `--check`, `--restore`, an unknown build (pattern path) and a non-matching file (refused).
- **In-game test passed on 2026-12-05** (Proton-Wineland 11.0 build 20261127, `PROTON_ENABLE_WAYLAND=1`, `WINE_D3D_CONFIG=renderer=vulkan`, fullscreen 1920x1080 on a 3840x2160 desktop): with both the hardware cursor (`UseHwCursor=1`) and the software cursor (`UseHwCursor=0`), there is no barrier at the top and no click offset. So open question 5.1 is answered: under Wine, `GetCursorPos` returns coordinates in the game's 1920x1080 space.
- **Still open:** a Windows test (section 6, step 5), to confirm the case where the fullscreen window keeps its title bar.

Purpose: explain exactly what the universal patch changes and why, so that anyone (human or AI assistant)
can check it or redo it without repeating the analysis.
Read `NOTES.md` first for the full background. This file only covers what the universal fix needs.

---

## 1. Starting point

- Game: *Battle Isle – The Andosia War*, GOG version, `bitaw.exe`
  - Original SHA-256: `7a75733177181cf331c014d990182d349ce4e2b168a75068fe9d34db3a29e94f`
  - 2 209 792 bytes, PE32 i386, MFC42 GUI application, DirectDraw/Direct3D 7
- **Current 1-byte patch** (applied, working under Wine/Proton): file offset `0x158393`, `75` → `EB`
  - Patched SHA-256: `ba38fc01f2b94313310e709a9c2ad8afae7f4014b3a7e74a7329ddf71c741806`
  - Tool: `patch_bitaw.py`
- **Weakness of the 1-byte patch:** it removes the fullscreen correction completely. On a system where the
  fullscreen window *keeps* its title bar (likely the case the developers designed for), the original
  code is correct and the 1-byte patch would *create* the offset.

**Goal of the universal fix:** in fullscreen, take the real mouse position in **screen coordinates**
instead of guessing it as "client coordinates + title bar + frame". That is correct with or without a title bar.

---

## 2. How the game handles the mouse (verified)

MFC message map in `.rdata` (entries of 24 bytes: msg, code, id, lastId, sig, handler):

| Message | Handler | Uses coordinates? |
|---|---|---|
| `WM_MOUSEMOVE` (0x200) | `0x558F60` | **yes**, this is the one with the bug |
| `WM_NCMOUSEMOVE` (0xA0) | `0x559000` | yes: in fullscreen it takes the point **as is** (NC messages use screen coordinates) |
| `WM_MOUSEWHEEL` (0x20A) | `0x558EE0` | no, only the wheel delta |
| `WM_LBUTTONDOWN/UP`, `WM_RBUTTONDOWN/UP`, `WM_MBUTTON*`, double clicks (0x201–0x209) | `0x5591C0`–`0x559240` | no; they call `0x477210(button, down)`, which uses the last stored position |

Stored mouse position: globals `0x15F811C` (x) and `0x15F8120` (y).  
Position consumer: `call 0x474780(x, y, dx, dy)`.  
Windowed flag: `0x66C13C`, read by `0x48FAF0` (returns `al = flag != 0`).

**This confirms the developers' model:** in fullscreen, the window keeps an invisible title bar at the top.
Over the title bar Windows sends `WM_NCMOUSEMOVE` (already in screen coordinates), and the game uses it unchanged.
Below it Windows sends `WM_MOUSEMOVE` (client coordinates), and the game adds caption + frame to convert to
screen coordinates. Under Wine the fullscreen window has no title bar (style becomes `WS_POPUP`), so
`WM_MOUSEMOVE` already covers the whole screen and the addition is wrong.

---

## 3. `OnMouseMove` in detail (`0x558F60`, original bytes)

MFC `afx_msg void OnMouseMove(UINT nFlags, CPoint point)`, `__thiscall`, `ret 0xc`.  
Let `E` be `esp` at function entry: `[E]`=return address, `[E+4]`=nFlags, `[E+8]`=point.x, `[E+0xc]`=point.y.

```asm
558f60  51                push ecx                  ; local slot L = [E-4]
558f61  8b 44 24 0c       mov  eax,[esp+0xc]        ; eax = point.x
558f65  8b 4c 24 10       mov  ecx,[esp+0x10]       ; ecx = point.y
558f69  53                push ebx
558f6a  56                push esi
558f6b  8b 35 74 44 5e 00 mov  esi,[0x5e4474]       ; GetSystemMetrics
558f71  57                push edi                  ; esp = E-0x10
558f72  6a 07             push 7
558f74  89 44 24 10       mov  [esp+0x10],eax       ; L      = x   ([E-4])
558f78  89 4c 24 1c       mov  [esp+0x1c],ecx       ; [E+8]  = y   (the x arg slot now holds y!)
558f7c  ff d6             call esi                  ; edi = SM_CXDLGFRAME
558f7e  6a 08             push 8
558f80  8b f8             mov  edi,eax
558f82  ff d6             call esi                  ; ebx = SM_CYDLGFRAME
558f84  6a 04             push 4
558f86  8b d8             mov  ebx,eax
558f88  ff d6             call esi                  ; esi = SM_CYCAPTION
558f8a  8b f0             mov  esi,eax
558f8c  e8 5f 6b f3 ff    call 0x48faf0             ; windowed?
558f91  84 c0             test al,al
558f93  75 18             jne  0x558fad             ; windowed -> clamp path
; ---- fullscreen branch: 24 bytes, 0x558F95 .. 0x558FAC (file 0x158395 .. 0x1583AC) ----
558f95  8b 4c 24 0c       mov  ecx,[esp+0xc]        ; x  (from L)
558f99  8b 44 24 18       mov  eax,[esp+0x18]       ; y  (from [E+8])
558f9d  03 f3             add  esi,ebx
558f9f  03 cf             add  ecx,edi              ; x += frame
558fa1  03 c6             add  eax,esi              ; y += caption + frame
558fa3  89 4c 24 0c       mov  [esp+0xc],ecx
558fa7  89 44 24 18       mov  [esp+0x18],eax
558fab  eb 12             jmp  0x558fbf
; ---- windowed branch ----
558fad  8d 54 24 18       lea  edx,[esp+0x18]       ; &y
558fb1  8d 44 24 0c       lea  eax,[esp+0xc]        ; &x
558fb5  52 50             push edx / push eax
558fb7  e8 64 ff ff ff    call 0x558f20             ; clamp x,y to the screen size
558fbc  83 c4 08          add  esp,8
; ---- common tail ----
558fbf  8b 4c 24 18       mov  ecx,[esp+0x18]       ; y
558fc3  a1 20 81 5f 01    mov  eax,[0x15f8120]      ; last y
558fc8  8b 3d 1c 81 5f 01 mov  edi,[0x15f811c]      ; last x
...                                                  ; calls 0x474780(x, y, x-lastx, y-lasty)
558fee  a3 1c 81 5f 01    mov  [0x15f811c],eax      ; store x
558ff3  89 0d 20 81 5f 01 mov  [0x15f8120],ecx      ; store y
558ffd  c2 0c 00          ret  0xc
```

When the fullscreen branch runs, `esp = E-0x10`, so:

| Stack | Meaning |
|---|---|
| `[esp+0x0c]` = `[E-4]` | x (local slot L) |
| `[esp+0x14]` = `[E+4]` | nFlags (**not used after this point**) |
| `[esp+0x18]` = `[E+8]` | y |

`[E+4]` and `[E+8]` are adjacent, so together they form a ready-made `POINT {x, y}`.
After the branch, only `ecx`/`eax`/`edi` are reloaded, and `ebx`/`esi` are no longer needed.
So clobbering `eax`/`ecx`/`edx` (as `GetCursorPos` does) is fine.

Useful imports (IAT, `call dword ptr [addr]`):

- `GetCursorPos` = `[0x5E4490]`
- `GetSystemMetrics` = `[0x5E4474]`
- `GetWindowRect` = `[0x5E4458]`

`ClientToScreen`, `ScreenToClient` and `GetClientRect` are **not** imported.

---

## 4. Proposed patch: fullscreen branch → `GetCursorPos`

Replace the 24 bytes at VA `0x558F95` (file offset `0x158395`), and keep the `jne` at `0x558F93` (`75 18`) **original**:

```asm
558f95  8d 44 24 14        lea  eax,[esp+0x14]        ; &POINT = [E+4] (nFlags slot + y slot)
558f99  50                 push eax
558f9a  ff 15 90 44 5e 00  call dword ptr [0x5e4490]  ; GetCursorPos(&pt)  (stdcall, pops arg)
558fa0  8b 44 24 14        mov  eax,[esp+0x14]        ; pt.x
558fa4  89 44 24 0c        mov  [esp+0xc],eax         ; -> L (x).  pt.y already sits in [E+8] = y slot
558fa8  eb 15              jmp  0x558fbf              ; common tail
558faa  90 90 90           nop (padding, unreachable)
```

| | Bytes (file offset `0x158395`, 24 bytes) |
|---|---|
| Original | `8b 4c 24 0c 8b 44 24 18 03 f3 03 cf 03 c6 89 4c 24 0c 89 44 24 18 eb 12` |
| New | `8d 44 24 14 50 ff 15 90 44 5e 00 8b 44 24 14 89 44 24 0c eb 15 90 90 90` |

The jump target was calculated by hand: next instruction at `0x558FAA`, target `0x558FBF`, so rel8 = `0x15`.
**Check this with `objdump` after patching.**

The unused `GetSystemMetrics` calls before the branch stay. They are harmless, and keeping them keeps the patch small.

### Why it should work everywhere

- **Windows with title bar:** `GetCursorPos` returns screen coordinates. That equals the original
  "client + caption + frame" result, without depending on the system metrics or theme.
- **Wine/Proton, or Windows with a borderless fullscreen window:** screen = client, so the result is
  correct as well (same as the 1-byte patch).
- **Windowed mode:** unchanged (the `jne` stays and the clamp path is untouched).

---

## 5. Open questions and risks (check these)

1. **Coordinate space under display-mode emulation.** Under Wine the game sets 1920x1080 while the
   desktop is 3840x2160. In the trace, the game's `ClipCursor` used `(0,0)-(1920,1080)`, so Wine
   virtualizes the coordinates for the app, and `GetCursorPos` should be in the same space.
   **Verify** with a `PROTON_LOG=+win,+cursor` run, or simply by testing in game.
2. **Timing:** `GetCursorPos` returns the *current* position, not the one in the message. The difference
   is at most one message, which is irrelevant for a cursor.
3. **Multiple monitors on Windows:** if the game's monitor is not the primary one at (0,0), screen
   coordinates are offset. The original code has the same assumption (DirectDraw fullscreen on the primary display).
4. **Clamping:** the fullscreen branch does not clamp, neither originally nor in this patch. Screen
   coordinates in exclusive fullscreen stay within the mode anyway. If needed, the clamp could be added by
   jumping to `0x558FAD` instead of `0x558FBF`. It is harmless there too, since it only clamps
   ([E-4] and [E+8] are its inputs).
5. **WM_NCMOUSEMOVE (`0x559000`)** already uses screen coordinates in fullscreen. With the new patch both
   handlers deliver the same coordinate space. No change needed.
6. **Windows test needed:** only a Windows user can confirm the "title bar kept" case. Ideally test on Windows 10/11, plus one older system or a VM.

---

## 6. How to implement and test (step by step)

1. **Work on a copy:** start from the GOG original and keep it. It must match the original SHA-256 (section 1).
2. **Check the precondition:** the 24 bytes at file offset `0x158395` must equal the "Original" row above,
   and `0x158393` must be `75 18`. If not, stop: the exe is a different version.
3. **Write the 24 new bytes.** Verify with:

   ```bash
   objdump -d -M intel --start-address=0x558f8c --stop-address=0x558fc3 bitaw.exe
   ```

   Expected: `jne 0x558fad`, `lea eax,[esp+0x14]`, `push eax`, `call DWORD PTR ds:0x5e4490`, …, `jmp 0x558fbf`.
   Also check with `cmp -l` that exactly the 24 bytes in `0x158395..0x1583AC` differ (and nothing else).
4. ✅ **Passed on 2026-12-05.** **Test under Wine/Proton:** setup as in `README.md` (Proton-Wineland, Wayland, `renderer=vulkan`).
   - Hardware cursor: clicks exactly at the arrow tip, and the top edge is reachable.
   - Software cursor (`UseHwCursor=0`): no barrier at the top.
   - Windowed mode (`RunWindowed=1`): note that it currently shows a black screen under Wine/Wayland, so it cannot be tested there.
   - Behaviour must be identical to the 1-byte patch.
5. **Windows test:** ask a tester (see section 5.6). The test is the same as above.
6. ✅ **Done.** **Extend `patch_bitaw.py`:** for example a `--universal` option that applies the 24-byte variant instead of
   the 1-byte variant. Use the same safety logic (hash check, pattern search, backup, verification). For an exe
   that already has the 1-byte patch: restore the original byte (`EB` → `75`) first, then apply the 24 bytes.
   Add the new patched SHA-256 to the script and to `README.md`.
7. ✅ **Done.** **Update the docs:** `README.md` (who should use which variant), `GOG-report.md` (offer the universal fix as the
   recommended solution), and the status at the top of this file.

---

### Note on the clamp (section 5.4)

The clamp helper `0x558F20` compares **both** x and y against the same global `[0x66C028]` (the width),
so in windowed mode y is effectively clamped to `width-1`, not `height-1`. That is an original game quirk.
The universal patch keeps jumping to the common tail (no clamp), as designed.

## 7. Practical tips for testing under Wine/Proton (Heroic)

- Check whether the game is running with `pgrep -x bitaw.exe` / `pgrep -x wineserver`.
  **Not** `pgrep -f bitaw`: it matches its own command line.
- Start the game from the command line (Heroic Flatpak, GOG version): `flatpak run com.heroicgameslauncher.hgl --no-gui "heroic://launch?appName=1207658954&runner=gog"`
- Wine trace: add the environment variable `PROTON_LOG=+win,+cursor` in Heroic (game settings → Advanced).
  The log is written to `~/.var/app/com.heroicgameslauncher.hgl/steam-0.log`.
  Do **not** turn off Heroic's "verbose logs", or Heroic writes no game log at all.
  Edit Heroic's game config only while Heroic is closed.
- The game rewrites its own registry settings (`HKCU\Software\Bluebyte\BattleIsle-TAW-Full\Settings`
  in the Wine prefix) and may reset `UseHwCursor`. Check it before testing.
- `objdump` is enough for everything here. The full disassembly of the original exe is not included
  (it is the game code); create it with `objdump -d -M intel bitaw.exe > bitaw.asm` (see `NOTES.md`).
- Address conversion for `.code`: file offset = VA − `0x400C00`.
