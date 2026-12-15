"""Orthographic software renders of the dumped mesh (flat shaded, coloured by label), bones and a metric grid.

python overlay.py DUMP.npz OUT.png [key=value ...]
  views=front,left,right,back,top   (front: camera at -Y; left: camera at +X (character's left side))
  box=x0,x1,y0,y1,z0,z1             keep only triangles whose centroid lies inside (cut away occluders)
  c=x,y,z  size=metres              view centre and visible extent (default whole body)
  bones=FILE.json|none  lab=FILE.npy  px=panel pixels
"""
import sys, json, colorsys, numpy as np
from PIL import Image, ImageDraw

d = np.load(sys.argv[1])
co, tris = d['co'], d['tris']
kw = dict(a.split('=', 1) for a in sys.argv[3:])
meta = json.load(open(sys.argv[1].replace('.npz', '') + '.json'))
bones = {} if kw.get('bones') == 'none' else (json.load(open(kw['bones']))['bones'] if 'bones' in kw else meta['bones'])
lab = np.load(kw['lab']) if 'lab' in kw else None
views = kw.get('views', 'front,left').split(',')
C = np.array([float(x) for x in kw.get('c', '0,0,0.95').split(',')])
SIZE = float(kw.get('size', '2.0'))
P = int(kw.get('px', '700'))
S = P / SIZE
box = [float(x) for x in kw['box'].split(',')] if 'box' in kw else None
pal = [(165, 165, 165)] + [tuple(int(255 * c) for c in colorsys.hsv_to_rgb((i * 0.618 + 0.02) % 1, 0.75, 1)) for i in range(30)]
# view: (screen-right axis vector, screen-up axis vector, toward-camera vector)
V = {'front': ((1, 0, 0), (0, 0, 1), (0, -1, 0)), 'back': ((-1, 0, 0), (0, 0, 1), (0, 1, 0)),
     'left': ((0, -1, 0), (0, 0, 1), (1, 0, 0)), 'right': ((0, 1, 0), (0, 0, 1), (-1, 0, 0)),
     'top': ((1, 0, 0), (0, 1, 0), (0, 0, 1))}
t = co[tris]
cen = t.mean(1)
keep = np.ones(len(tris), bool)
if box:
    for i in range(3):
        keep &= (cen[:, i] >= box[2 * i]) & (cen[:, i] <= box[2 * i + 1])
nrm = np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0])
nrm /= np.linalg.norm(nrm, axis=1)[:, None] + 1e-12
img = Image.new('RGB', (P * len(views), P), (18, 18, 22))
dr = ImageDraw.Draw(img)
for k, vn in enumerate(views):
    R, U, F = (np.array(a, float) for a in V[vn])
    ox = k * P

    def proj(p):
        q = p - C
        return ox + P / 2 + (q @ R) * S, P / 2 - (q @ U) * S
    # grid every 5 cm, labelled every 10 cm (world coordinates along the screen axes)
    ar, au = int(np.argmax(np.abs(R))), int(np.argmax(np.abs(U)))
    for axis, vec, horiz in ((ar, R, False), (au, U, True)):
        c0 = C[axis]
        for g in np.arange(np.floor((c0 - SIZE) * 20) / 20, c0 + SIZE, 0.05):
            off = (g - c0) * vec[axis] * S
            col = (55, 55, 62) if abs(round(g * 20) % 2) else (85, 85, 95)
            if horiz:
                y = P / 2 - off
                dr.line([(ox, y), (ox + P, y)], fill=col)
                if col[0] == 85:
                    dr.text((ox + 2, y - 11), f'{"xyz"[axis]}{g:+.1f}', fill=(120, 120, 140))
            else:
                x = ox + P / 2 + off
                dr.line([(x, 0), (x, P)], fill=col)
                if col[0] == 85:
                    dr.text((x + 2, P - 12), f'{"xyz"[axis]}{g:+.1f}', fill=(120, 120, 140))
    depth = cen @ F
    shade = 0.30 + 0.70 * np.abs(nrm @ F)
    for i in np.argsort(depth):
        if not keep[i]:
            continue
        base = pal[int(lab[tris[i]].max() if lab is not None else 0) + (1 if lab is not None else 0)] if lab is not None else pal[0]
        if lab is not None:
            ls = lab[tris[i]]
            base = pal[int(np.bincount(ls).argmax()) + 1]
        dr.polygon([proj(q) for q in t[i]], fill=tuple(int(c * shade[i]) for c in base))
    for n, (h, tl) in bones.items():
        a, b = proj(np.array(h)), proj(np.array(tl))
        dr.line([a, b], fill=(255, 255, 0), width=2)
        dr.ellipse([a[0] - 3, a[1] - 3, a[0] + 3, a[1] + 3], outline=(255, 80, 0))
    dr.text((ox + 6, 6), vn, fill=(255, 255, 255))
    dr.line([(ox + P - 1, 0), (ox + P - 1, P)], fill=(90, 90, 90))
img.save(sys.argv[2])
