"""Horizontal (or other axis) cross-sections of the dumped mesh, drawn with PIL, coloured by dominant bone.

python slices.py DUMP.npz OUT.png axis z1,z2,... [labels-file]
"""
import sys, json, colorsys, numpy as np
from PIL import Image, ImageDraw

d = np.load(sys.argv[1])
meta = json.load(open(sys.argv[1].replace('.npz', '') + '.json')) if len(sys.argv) < 6 else None
co, tris = d['co'], d['tris']
axis = 'xyz'.index(sys.argv[3])
hs = [float(x) for x in sys.argv[4].split(',')]
lab = np.load(sys.argv[5]) if len(sys.argv) > 5 else d['W'].argmax(1)
nl = int(lab.max()) + 1
pal = [tuple(int(255 * c) for c in colorsys.hsv_to_rgb((i * 0.618) % 1, 0.8, 1)) for i in range(nl)]
u, v = [i for i in range(3) if i != axis]
import os
S, P = int(os.environ.get('SL_S', 300)), int(os.environ.get('SL_P', 360))          # px per metre, panel size
cols = 4
rows = (len(hs) + cols - 1) // cols
img = Image.new('RGB', (cols * P, rows * P), (20, 20, 24))
dr = ImageDraw.Draw(img)
cu = float(os.environ.get('SL_CU', 0.0))
cv = float(os.environ.get('SL_CV', 0.0 if axis == 2 else 0.95))
full = img
for k, h in enumerate(hs):
    img = Image.new('RGB', (P, P), (20, 20, 24)); dr = ImageDraw.Draw(img)
    px0, py0 = (k % cols) * P, (k // cols) * P
    ox, oy = P // 2, P // 2
    dr.rectangle([ox - P // 2, oy - P // 2, ox + P // 2 - 1, oy + P // 2 - 1], outline=(60, 60, 60))
    dr.text((ox - P // 2 + 4, oy - P // 2 + 4), f'{"xyz"[axis]}={h:.2f}', fill=(255, 255, 0))
    # axes
    for g in np.arange(-1, 1.01, 0.05):
        col = (70, 70, 80) if abs(round(g * 20)) % 2 == 0 else (38, 38, 44)
        x = ox + (g + round(cu * 20) / 20 - cu) * S; y = oy - (g + round(cv * 20) / 20 - cv) * S
        dr.line([x, oy - P // 2, x, oy + P // 2], fill=col); dr.line([ox - P // 2, y, ox + P // 2, y], fill=col)
    dr.text((ox + P // 2 - 120, oy - P // 2 + 4), f'grid 5cm c=({cu:.2f},{cv:.2f})', fill=(150, 150, 150))
    t = co[tris]                       # (n,3,3)
    s = t[:, :, axis] - h
    for i in np.where((s.min(1) < 0) & (s.max(1) > 0))[0]:
        pts = []
        for a, b in ((0, 1), (1, 2), (2, 0)):
            if (s[i, a] < 0) != (s[i, b] < 0):
                w = s[i, a] / (s[i, a] - s[i, b])
                pts.append(t[i, a] + w * (t[i, b] - t[i, a]))
        if len(pts) == 2:
            c = pal[lab[tris[i, 0]]]
            # image: u to the right, v up (for z-slices: x right, y up => forward (-y) is down)
            p0 = (ox + (pts[0][u] - cu) * S, oy - (pts[0][v] - cv) * S)
            p1 = (ox + (pts[1][u] - cu) * S, oy - (pts[1][v] - cv) * S)
            dr.line([p0, p1], fill=c, width=2)
    full.paste(img, (px0, py0))
full.save(sys.argv[2])
if meta:
    print({n: pal[i] for i, n in enumerate(meta['names'])})
