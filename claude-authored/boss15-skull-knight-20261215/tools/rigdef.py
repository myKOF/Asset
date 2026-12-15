"""BOSS15 skeleton (Blender armature space: metres, +X = character's left, -Y = forward, +Z = up).

Joint centres come from cross-section loops of the source mesh (tools/contours.py): the supplied auto-rig
had them roughly right but its hand bones ran 0.28 m long, through the shield and down past the knee,
so the shield and the staff were skinned across hand + forearm and bent with the wrist.
"""
import math

CX = -0.05                       # body centre line (the sculpt stands slightly to the character's right)
BODY = [
    ('Hips', None, (CX, -0.13, 0.93), (CX, -0.135, 1.06)),
    ('Spine', 'Hips', (CX, -0.135, 1.06), (CX, -0.13, 1.17)),
    ('Spine1', 'Spine', (CX, -0.13, 1.17), (CX, -0.115, 1.29)),
    ('Spine2', 'Spine1', (CX, -0.115, 1.29), (CX, -0.10, 1.44)),
    ('Neck', 'Spine2', (CX, -0.10, 1.44), (CX, -0.12, 1.56)),
    ('Head', 'Neck', (CX, -0.12, 1.56), (CX, -0.14, 1.78)),
    ('LeftShoulder', 'Spine2', (0.00, -0.10, 1.41), (0.15, -0.10, 1.42)),
    ('LeftArm', 'LeftShoulder', (0.15, -0.10, 1.42), (0.245, -0.115, 1.20)),
    ('LeftForeArm', 'LeftArm', (0.245, -0.115, 1.20), (0.322, -0.16, 0.91)),
    ('LeftHand', 'LeftForeArm', (0.322, -0.16, 0.91), (0.362, -0.20, 0.83)),
    ('RightShoulder', 'Spine2', (-0.10, -0.09, 1.41), (-0.245, -0.08, 1.405)),
    ('RightArm', 'RightShoulder', (-0.245, -0.08, 1.405), (-0.34, -0.06, 1.18)),
    ('RightForeArm', 'RightArm', (-0.34, -0.06, 1.18), (-0.445, -0.28, 1.045)),
    ('RightHand', 'RightForeArm', (-0.445, -0.28, 1.045), (-0.47, -0.37, 0.99)),
    ('LeftUpLeg', 'Hips', (0.055, -0.14, 0.90), (0.145, -0.14, 0.52)),
    ('LeftLeg', 'LeftUpLeg', (0.145, -0.14, 0.52), (0.178, -0.065, 0.12)),
    ('LeftFoot', 'LeftLeg', (0.178, -0.065, 0.12), (0.19, -0.18, 0.03)),
    ('LeftToeBase', 'LeftFoot', (0.19, -0.18, 0.03), (0.20, -0.28, 0.02)),
    ('RightUpLeg', 'Hips', (-0.165, -0.13, 0.90), (-0.255, -0.13, 0.52)),
    ('RightLeg', 'RightUpLeg', (-0.255, -0.13, 0.52), (-0.30, -0.035, 0.12)),
    ('RightFoot', 'RightLeg', (-0.30, -0.035, 0.12), (-0.33, -0.17, 0.03)),
    ('RightToeBase', 'RightFoot', (-0.33, -0.17, 0.03), (-0.35, -0.29, 0.02)),
]
# staff axis through the right fist (fitted on the shaft above and below the fist), used to seat the sword grip
STAFF_C = (-0.432, -0.369, 0.972)
STAFF_D = (-0.223, -0.089, 0.971)
GRIP_Z = 0.995                    # fist centre height on that axis

# shield plate: normal (faces front-left) and in-plane width axis; plate mid-surface at n.p ~ 0.40
SHIELD_N = (0.722, -0.692, 0.0)
SHIELD_T = (-0.692, -0.722, 0.0)

# cloth: chains hang from a ring around the hips; angle 0 = front (-Y), +90 = character's left (+X)
SKIRT_C = (CX, -0.11)
SKIRT_ANGLES = [0, 45, 90, 135, 180, -135, -90, -45]
SKIRT_Z = [0.93, 0.64, 0.34, 0.02]          # joint heights down each chain
CLOTH_TOP = 0.95                             # below this, everything that is not leg / shield is cloth


def chain_name(a, j):
    tag = {0: 'F', 45: 'FL', 90: 'L', 135: 'BL', 180: 'B', -135: 'BR', -90: 'R', -45: 'FR'}[a]
    return f'Skirt_{tag}{j + 1}'


def angle_of(x, y):
    """Angle around the skirt centre in degrees, 0 = front, +90 = character's left."""
    return math.degrees(math.atan2(x - SKIRT_C[0], -(y - SKIRT_C[1])))
