"""Font available in fresh clones, unmodified OFL Cairo."""
from pathlib import Path

def toolkit_font():
    font=Path(__file__).resolve().parent.parent/'third_party/cairo/Cairo.ttf'
    if not font.is_file():raise ValueError('bundled Cairo font missing')
    return font


def fitted_size(text,preferred,max_width,max_height):
    """Conservative ink/advance bounds; refuse unreadable overflow, never truncate."""
    from PIL import ImageFont
    if not text or not text.strip() or any(ord(c)<32 for c in text):
        raise ValueError('label must be nonempty single-line text without control characters')
    for size in range(int(preferred),7,-1):
        font=ImageFont.truetype(str(toolkit_font()),size)
        left,top,right,bottom=font.getbbox(text)
        # Extra margin covers differences between Pillow and FFmpeg shaping.
        width=max(font.getlength(text),right-left)*1.12
        if width<=max_width and (bottom-top)*1.12<=max_height:return size
    raise ValueError('label too wide at readable size; shorten it or use a larger source')


def label_png(text,size,path):
    from PIL import Image,ImageDraw,ImageFont,features
    if any('\u0600'<=c<='\u06ff' for c in text) and not features.check('raqm'):
        raise ValueError('Arabic labels require Pillow with RAQM shaping support')
    font=ImageFont.truetype(str(toolkit_font()),size)
    box=font.getbbox(text);width=round(max(font.getlength(text),box[2]-box[0]))+4;height=box[3]-box[1]+4
    image=Image.new('RGBA',(width,height));ImageDraw.Draw(image).text((2-box[0],2-box[1]),text,font=font,fill='white')
    image.save(path)
    return width,height
