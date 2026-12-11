"""BOSS12 skeleton in CENTERED coordinates: source mesh shifted by -SHIFT so the body axis is x=y=0.
glTF import axes: +X = character left, -Y = forward, +Z = up. z is still source height (robe tips at -1.0)."""
SHIFT = (0.10, 0.04, 0.0)
CENTER = [
    ('Hips', None, (0, 0.0, 0.04), (0, 0.0, 0.17)),
    ('Spine', 'Hips', (0, 0.0, 0.17), (0, 0.0, 0.30)),
    ('Spine1', 'Spine', (0, 0.0, 0.30), (0, 0.01, 0.43)),
    ('Spine2', 'Spine1', (0, 0.01, 0.43), (0, 0.01, 0.56)),
    ('Neck', 'Spine2', (0, 0.01, 0.56), (0, -0.01, 0.65)),
    ('Head', 'Neck', (0, -0.01, 0.65), (0, -0.03, 0.88)),
    # hanging robe chain (no legs): follow-through on the tattered skirt
    ('Robe1', 'Hips', (0, 0.0, 0.04), (0, 0.0, -0.22)),
    ('Robe2', 'Robe1', (0, 0.0, -0.22), (0, 0.0, -0.48)),
    ('Robe3', 'Robe2', (0, 0.0, -0.48), (0, 0.0, -0.74)),
    ('Robe4', 'Robe3', (0, 0.0, -0.74), (0, 0.0, -1.00)),
]
ARMS = {
    'Left': [('Shoulder', 'Spine2', (0.03, 0.01, 0.55), (0.17, 0.02, 0.55)),
             ('Arm', 'Shoulder', (0.17, 0.02, 0.55), (0.25, 0.01, 0.31)),
             ('ForeArm', 'Arm', (0.25, 0.01, 0.31), (0.06, -0.14, 0.27)),
             ('Hand', 'ForeArm', (0.06, -0.14, 0.27), (0.015, -0.19, 0.255)),
             ('Fingers', 'Hand', (0.015, -0.19, 0.255), (-0.01, -0.215, 0.25))],
    'Right': [('Shoulder', 'Spine2', (-0.03, 0.01, 0.55), (-0.17, 0.02, 0.55)),
              ('Arm', 'Shoulder', (-0.17, 0.02, 0.55), (-0.27, 0.0, 0.30)),
              ('ForeArm', 'Arm', (-0.27, 0.0, 0.30), (-0.18, -0.14, 0.45)),
              ('Hand', 'ForeArm', (-0.18, -0.14, 0.45), (-0.14, -0.19, 0.475)),
              ('Fingers', 'Hand', (-0.14, -0.19, 0.475), (-0.115, -0.215, 0.49))],
}
BONES = list(CENTER)
for side, chain in ARMS.items():
    for n, par, h, t in chain:
        BONES.append((side + n, par if par == 'Spine2' else side + par, h, t))
