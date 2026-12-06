"""Необязательные зависимости: winreg (только Windows) и Pillow (гладкая графика)."""


try:
    import winreg
except ImportError:  # не Windows
    winreg = None

try:
    from PIL import Image, ImageChops, ImageDraw, ImageFont, ImageTk

    HAS_PIL = True
    RESAMPLE = getattr(getattr(Image, "Resampling", Image), "LANCZOS")
except Exception:
    HAS_PIL = False
    Image = ImageChops = ImageDraw = ImageFont = ImageTk = RESAMPLE = None
