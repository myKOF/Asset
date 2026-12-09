"""gif.py FRAME_DIR OUT.gif [sheet OUT.png f1,f2,...]"""
import sys, glob, os
from PIL import Image, ImageDraw

src = sys.argv[1]
mode = sys.argv[3] if len(sys.argv) > 3 else 'gif'


def pair(f):
    a = Image.open(f'{src}/side_{f:03d}.png').convert('RGB')
    b = Image.open(f'{src}/q34_{f:03d}.png').convert('RGB')
    im = Image.new('RGB', (a.width + b.width, a.height))
    im.paste(a, (0, 0)); im.paste(b, (a.width, 0))
    return im


if mode == 'gif':
    frames = sorted(int(os.path.basename(p)[5:8]) for p in glob.glob(f'{src}/side_*.png'))
    ims = [pair(f) for f in frames]
    pal = [im.convert('P', palette=Image.ADAPTIVE, colors=255) for im in ims]
    # half speed (30 fps clip shown at 15 fps = 66.7 ms/frame) so the motion is easy to read; GIF timing is in
    # 10 ms steps, so alternate 70/70/60 ms to average exactly 66.7 ms
    durations = [(70, 70, 60)[i % 3] for i in range(len(pal))]
    pal[0].save(sys.argv[2], save_all=True, append_images=pal[1:], duration=durations, loop=0, disposal=2)
else:
    fs = [int(x) for x in sys.argv[4].split(',')]
    for view in ('side', 'q34'):
        ims = [Image.open(f'{src}/{view}_{f:03d}.png').convert('RGB').resize((240, 240)) for f in fs]
        sheet = Image.new('RGB', (240 * len(ims), 240))
        for i, (f, im) in enumerate(zip(fs, ims)):
            ImageDraw.Draw(im).text((4, 4), f'f{f}', fill=(255, 255, 0))
            sheet.paste(im, (240 * i, 0))
        sheet.save(sys.argv[2].replace('.png', f'_{view}.png'))
