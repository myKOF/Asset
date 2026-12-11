"""sheet.py DIR OUT.png f1,f2,... views  -> one contact sheet, rows = views"""
import sys
from PIL import Image, ImageDraw
d, out, fr, views = sys.argv[1], sys.argv[2], [int(x) for x in sys.argv[3].split(',')], sys.argv[4].split(',')
T = 1024 // len(fr)
sheet = Image.new('RGB', (T * len(fr), T * len(views)))
for r, v in enumerate(views):
    for i, f in enumerate(fr):
        im = Image.open(f'{d}/{v}_{f:03d}.png').convert('RGB').resize((T, T))
        ImageDraw.Draw(im).text((4, 4), f'{v} f{f}', fill=(255, 255, 0))
        sheet.paste(im, (T * i, T * r))
sheet.save(out)
