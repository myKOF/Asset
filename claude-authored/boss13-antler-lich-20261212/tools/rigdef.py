"""BOSS13 (antlered lich mage, robe to the floor, staff in the right hand, orb over the left palm).
Skeleton in CENTERED coordinates: source mesh shifted by -SHIFT so the body axis is x=y=0.
glTF import axes: +X = character left, -Y = forward, +Z = up. z is still source height (floor at -0.954)."""
SHIFT = (0.0, -0.08, 0.0)
FLOOR = -0.954
CENTER = [
    ('Hips', None, (0, 0.0, 0.00), (0, 0.0, 0.14)),
    ('Spine', 'Hips', (0, 0.0, 0.14), (0, 0.0, 0.27)),
    ('Spine1', 'Spine', (0, 0.0, 0.27), (0, 0.0, 0.39)),
    ('Spine2', 'Spine1', (0, 0.0, 0.39), (0, -0.01, 0.51)),
    ('Neck', 'Spine2', (0, -0.01, 0.51), (0, -0.02, 0.61)),
    ('Head', 'Neck', (0, -0.02, 0.61), (0, -0.05, 0.86)),
    # robe to the floor (no legs): follow-through chain
    ('Robe1', 'Hips', (0, 0.0, 0.00), (0, 0.0, -0.24)),
    ('Robe2', 'Robe1', (0, 0.0, -0.24), (0, 0.0, -0.48)),
    ('Robe3', 'Robe2', (0, 0.0, -0.48), (0, 0.0, -0.72)),
    ('Robe4', 'Robe3', (0, 0.0, -0.72), (0, 0.0, -0.95)),
]
ARMS = {
    'Left': [('Shoulder', 'Spine2', (0.03, 0.0, 0.50), (0.18, 0.01, 0.50)),
             ('Arm', 'Shoulder', (0.18, 0.01, 0.50), (0.30, -0.06, 0.27)),
             ('ForeArm', 'Arm', (0.30, -0.06, 0.27), (0.39, -0.21, 0.41)),
             ('Hand', 'ForeArm', (0.39, -0.21, 0.41), (0.41, -0.25, 0.465)),
             ('Fingers', 'Hand', (0.41, -0.25, 0.465), (0.42, -0.26, 0.495)),
             # wide hanging sleeve: root half way down the forearm, flap hangs to ~0.36 below the hips
             ('Sleeve1', 'ForeArm', (0.345, -0.135, 0.34), (0.36, -0.11, 0.02)),
             ('Sleeve2', 'Sleeve1', (0.36, -0.11, 0.02), (0.36, -0.10, -0.36))],
    'Right': [('Shoulder', 'Spine2', (-0.03, 0.0, 0.50), (-0.18, 0.01, 0.50)),
              ('Arm', 'Shoulder', (-0.18, 0.01, 0.50), (-0.27, -0.04, 0.26)),
              ('ForeArm', 'Arm', (-0.27, -0.04, 0.26), (-0.355, -0.21, 0.30)),
              ('Hand', 'ForeArm', (-0.355, -0.21, 0.30), (-0.375, -0.26, 0.325)),
              ('Fingers', 'Hand', (-0.375, -0.26, 0.325), (-0.385, -0.30, 0.335)),
              ('Sleeve1', 'ForeArm', (-0.3125, -0.125, 0.28), (-0.31, -0.13, -0.01)),
              ('Sleeve2', 'Sleeve1', (-0.31, -0.13, -0.01), (-0.31, -0.13, -0.36))],
}
BONES = list(CENTER)
for side, chain in ARMS.items():
    for n, par, h, t in chain:
        BONES.append((side + n, par if par == 'Spine2' else side + par, h, t))
# props (centered coordinates)
ORB_C, ORB_R = (0.425, -0.262 + 0.0, 0.538), 0.085          # already centered (sphere fit)
GRIP_R = (-0.38, -0.26, 0.33)                                 # right fist around the staff
STAFF_TOP_PT = (-0.45, -0.25, 0.92)                           # a vertex on the staff skull
