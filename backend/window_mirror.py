from __future__ import annotations

import ctypes
from ctypes import wintypes
import io
import os
import subprocess
from typing import Optional

from PIL import Image, ImageDraw

try:
    import MetaTrader5 as mt5  # type: ignore
except Exception:
    mt5 = None

user32 = ctypes.windll.user32
gdi32 = ctypes.windll.gdi32

PW_RENDERFULLCONTENT = 2
SW_RESTORE = 9
DIB_RGB_COLORS = 0
BI_RGB = 0


class BITMAPINFOHEADER(ctypes.Structure):
    _fields_ = [
        ("biSize", wintypes.DWORD),
        ("biWidth", wintypes.LONG),
        ("biHeight", wintypes.LONG),
        ("biPlanes", wintypes.WORD),
        ("biBitCount", wintypes.WORD),
        ("biCompression", wintypes.DWORD),
        ("biSizeImage", wintypes.DWORD),
        ("biXPelsPerMeter", wintypes.LONG),
        ("biYPelsPerMeter", wintypes.LONG),
        ("biClrUsed", wintypes.DWORD),
        ("biClrImportant", wintypes.DWORD),
    ]


class BITMAPINFO(ctypes.Structure):
    _fields_ = [
        ("bmiHeader", BITMAPINFOHEADER),
        ("bmiColors", wintypes.DWORD * 3),
    ]


def _get_window_text(hwnd: int) -> str:
    length = user32.GetWindowTextLengthW(hwnd)
    if length <= 0:
        return ""
    buf = ctypes.create_unicode_buffer(length + 1)
    user32.GetWindowTextW(hwnd, buf, length + 1)
    return buf.value


def find_mt5_hwnd(login: Optional[int] = None) -> Optional[int]:
    """Find the top-level MetaTrader 5 terminal64 window."""
    matches: list[int] = []
    login_str = str(login) if login else ""

    @ctypes.WINFUNCTYPE(ctypes.c_bool, wintypes.HWND, wintypes.LPARAM)
    def enum_cb(hwnd, _lparam):
        if not user32.IsWindowVisible(hwnd):
            return True
        title = _get_window_text(hwnd)
        if not title:
            return True
        low = title.lower()
        if "metatrader 5" in low or (login_str and login_str in low):
            matches.append(hwnd)
        return True

    user32.EnumWindows(enum_cb, 0)
    return matches[0] if matches else None


def focus_or_launch_mt5(login: Optional[int] = None) -> tuple[bool, str]:
    hwnd = find_mt5_hwnd(login)
    if hwnd:
        if user32.IsIconic(hwnd):
            user32.ShowWindow(hwnd, SW_RESTORE)
        user32.SetForegroundWindow(hwnd)
        return True, f"Focused MT5 window: {_get_window_text(hwnd)}"

    # Try launching terminal64.exe visibly using mt5.terminal_info().path
    exe_path: Optional[str] = None
    if mt5 is not None:
        try:
            info = mt5.terminal_info()
            if info and getattr(info, "path", None):
                candidate = os.path.join(info.path, "terminal64.exe")
                if os.path.exists(candidate):
                    exe_path = candidate
        except Exception:
            pass

    if not exe_path:
        for p in [
            r"C:\Program Files\MetaTrader 5\terminal64.exe",
            r"C:\Program Files (x86)\MetaTrader 5\terminal64.exe",
        ]:
            if os.path.exists(p):
                exe_path = p
                break

    if exe_path:
        subprocess.Popen([exe_path], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return True, f"Launched MT5 terminal ({exe_path})"

    return False, "Could not find a visible MetaTrader 5 window or terminal64.exe."


def capture_mt5_jpeg(login: Optional[int] = None) -> bytes:
    hwnd = find_mt5_hwnd(login)
    if not hwnd:
        return _placeholder_jpeg(
            "MT5 Window Not Visible",
            "terminal64.exe is running in background mode or minimized.\nClick 'Open / Focus MT5' above to display your MetaTrader 5 terminal.",
        )

    rect = wintypes.RECT()
    if not user32.GetWindowRect(hwnd, ctypes.byref(rect)):
        return _placeholder_jpeg("MT5 Capture Unavailable", "Unable to read MT5 window bounds.")

    width = rect.right - rect.left
    height = rect.bottom - rect.top
    if width < 100 or height < 100:
        return _placeholder_jpeg(
            "MT5 Window Minimized",
            "MetaTrader 5 is currently minimized.\nClick 'Open / Focus MT5' above to restore it.",
        )

    hwnd_dc = user32.GetWindowDC(hwnd)
    mem_dc = gdi32.CreateCompatibleDC(hwnd_dc)
    bmp = gdi32.CreateCompatibleBitmap(hwnd_dc, width, height)
    old_obj = gdi32.SelectObject(mem_dc, bmp)

    try:
        ok = user32.PrintWindow(hwnd, mem_dc, PW_RENDERFULLCONTENT)
        if not ok:
            user32.PrintWindow(hwnd, mem_dc, 0)

        bmi = BITMAPINFO()
        bmi.bmiHeader.biSize = ctypes.sizeof(BITMAPINFOHEADER)
        bmi.bmiHeader.biWidth = width
        bmi.bmiHeader.biHeight = -height  # top-down DIB
        bmi.bmiHeader.biPlanes = 1
        bmi.bmiHeader.biBitCount = 32
        bmi.bmiHeader.biCompression = BI_RGB

        buf_size = width * height * 4
        raw = ctypes.create_string_buffer(buf_size)
        gdi32.GetDIBits(mem_dc, bmp, 0, height, raw, ctypes.byref(bmi), DIB_RGB_COLORS)

        img = Image.frombuffer("RGBA", (width, height), raw, "raw", "BGRA", 0, 1).convert("RGB")
        # Resize smoothly if huge so stream stays crisp & fast
        if img.width > 1400:
            ratio = 1400 / img.width
            img = img.resize((1400, int(img.height * ratio)), Image.Resampling.BILINEAR)

        out = io.BytesIO()
        img.save(out, format="JPEG", quality=82)
        return out.getvalue()
    finally:
        gdi32.SelectObject(mem_dc, old_obj)
        gdi32.DeleteObject(bmp)
        gdi32.DeleteDC(mem_dc)
        user32.ReleaseDC(hwnd, hwnd_dc)


def _placeholder_jpeg(title: str, subtitle: str) -> bytes:
    img = Image.new("RGB", (960, 420), (9, 14, 23))
    draw = ImageDraw.Draw(img)
    draw.rectangle([(18, 18), (942, 402)], outline=(46, 63, 94), width=2)
    draw.text((48, 150), title, fill=(245, 158, 11))
    draw.text((48, 190), subtitle, fill=(148, 163, 184))
    out = io.BytesIO()
    img.save(out, format="JPEG", quality=85)
    return out.getvalue()
