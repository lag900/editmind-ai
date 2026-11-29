"""Font available in fresh clones, unmodified OFL Cairo."""
from pathlib import Path

def toolkit_font():
    font=Path(__file__).resolve().parent.parent/'third_party/cairo/Cairo.ttf'
    if not font.is_file():raise ValueError('bundled Cairo font missing')
    return font
