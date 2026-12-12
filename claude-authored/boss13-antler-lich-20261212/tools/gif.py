"""gif.py FRAME_DIR OUT.gif LABEL N  -> side|q34 pairs, half speed (30 fps clip shown at 15 fps)."""
import sys
from PIL import Image, ImageDraw
src, out, label, n = sys.argv[1], sys.argv[2], sys.argv[3], int(sys.argv[4])
ims = []
for f in range(n + 1):
    a = Image.open(f'{src}/side_{f:03d}.png').convert('RGB')
    b = Image.open(f'{src}/q34_{f:03d}.png').convert('RGB')
    im = Image.new('RGB', (a.width + b.width, a.height)); im.paste(a, (0, 0)); im.paste(b, (a.width, 0))
    ImageDraw.Draw(im).text((8, 8), f'{label}  f{f}/{n}  (half speed)', fill=(255, 255, 140))
    ims.append(im.convert('P', palette=Image.ADAPTIVE, colors=255))
dur = [(70, 70, 60)[i % 3] for i in range(len(ims))]   # 66.7 ms average = half of 30 fps
ims[0].save(out, save_all=True, append_images=ims[1:], duration=dur, loop=0, disposal=2)
print('GIF', out, len(ims))
