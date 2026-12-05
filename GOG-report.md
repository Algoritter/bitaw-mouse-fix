Subject: Battle Isle – The Andosia War: mouse offset / unreachable top edge in fullscreen – root cause and tested fix

Hello GOG team,

In fullscreen mode, the mouse in Battle Isle – The Andosia War (GOG version, bitaw.exe, SHA-256 7a75733177181cf331c014d990182d349ce4e2b168a75068fe9d34db3a29e94f) behaves in one of two broken ways:

- Software cursor: the cursor cannot reach the top edge of the screen (an invisible barrier about 29 px high).
- Hardware cursor: clicks land about 29 px below the arrow tip (and 3 px to the right).

I tracked down the cause in the executable.

**Root cause**

The WM_MOUSEMOVE handler (VA 0x558F60) checks a "windowed mode" flag (function 0x48FAF0, global 0x66C13C). In fullscreen it adds GetSystemMetrics(SM_CXDLGFRAME) to x and GetSystemMetrics(SM_CYCAPTION) + GetSystemMetrics(SM_CYDLGFRAME) to y. The code assumes the fullscreen window still has a title bar and frame at (0,0).

When the DirectDraw/Direct3D runtime turns the fullscreen window into a borderless WS_POPUP window, the client area already covers the whole screen. The game then shifts the mouse position by the title bar + frame height. The click handlers use this stored position, so both symptoms come from this one addition.

I confirmed this with Wine/Proton (Linux, Wayland). Modern Windows setups or DirectDraw wrappers that make the fullscreen window borderless may be affected as well.

**Recommended fix: read the real cursor position (24 bytes, tested)**

Instead of adding fixed system metrics, the fullscreen branch can ask Windows for the real cursor position in screen coordinates with GetCursorPos, which bitaw.exe already imports (IAT 0x5E4490). This is correct whether the fullscreen window keeps its title bar or not.

Replace the 24 bytes of the fullscreen branch at VA 0x558F95 (file offset 0x158395) and keep the jne at 0x558F93 unchanged:

```
Original: 8b 4c 24 0c 8b 44 24 18 03 f3 03 cf 03 c6 89 4c 24 0c 89 44 24 18 eb 12
New:      8d 44 24 14 50 ff 15 90 44 5e 00 8b 44 24 14 89 44 24 0c eb 15 90 90 90
```

```asm
558f95  lea  eax,[esp+0x14]        ; &POINT in the (unused) nFlags slot + y slot
558f99  push eax
558f9a  call dword ptr [0x5e4490]  ; GetCursorPos
558fa0  mov  eax,[esp+0x14]        ; pt.x
558fa4  mov  [esp+0xc],eax         ; -> local x; pt.y is already in the y slot
558fa8  jmp  0x558fbf              ; common tail (unchanged)
558faa  nop / nop / nop
```

The exe has no relocations (fixed ImageBase 0x400000), so the absolute IAT address is safe. Windowed mode is untouched.
Patched SHA-256: 1f2d4ceef29ca4c796b3d5ddf241ed8211be4e4145a2bc053374c658db82e2a8

Result under Wine/Proton: with both the hardware cursor and the software cursor, the top edge is reachable and clicks land exactly at the arrow tip. I could not test it on Windows; it would be great if you could confirm it there, especially on a system where the fullscreen window keeps its title bar.

**Simpler alternative (1 byte, Wine/Proton only)**

Changing the jne at VA 0x558F93 (file offset 0x158393) from 75 18 to EB 18 makes the handler always take the windowed path, which adds nothing. This also fixes Wine/Proton (SHA-256 ba38fc01f2b94313310e709a9c2ad8afae7f4014b3a7e74a7329ddf71c741806), but on a system where the fullscreen window keeps its title bar it would introduce the offset there, so the 24-byte fix above is preferable.

Tested setup: GOG version via Heroic Games Launcher, Proton-Wineland 11.0 (build 20261127) with PROTON_ENABLE_WAYLAND=1 (Wine Wayland driver) and WINE_D3D_CONFIG=renderer=vulkan (wined3d Vulkan renderer), fullscreen 1920x1080, tested with UseHwCursor=1 and UseHwCursor=0.

It would be great if this fix could be included in a GOG update, or at least published as a community fix.

Thank you!
