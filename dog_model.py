"""A continuous, seated puppy silhouette for the dot rotation."""
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageChops

SCALE = 1.14
OFFSET = (0, -17, 0)


def surface(rng):
    # Pixel coordinates use a negative height for the head and +Z for the face.
    axes = (
        np.arange(-230, 231, 5.0, dtype=np.float32),
        np.arange(-295, 251, 5.0, dtype=np.float32),
        np.arange(-220, 205, 5.0, dtype=np.float32),
    )
    x, y, z = np.meshgrid(*axes, indexing="ij", sparse=True)

    def oval(center, radii):
        cx, cy, cz = center
        rx, ry, rz = radii
        return (np.sqrt(((x-cx)/rx)**2 + ((y-cy)/ry)**2 + ((z-cz)/rz)**2) - 1) * min(radii)

    def join(a, b, radius):
        blend = np.maximum(radius - np.abs(a - b), 0) / radius
        return np.minimum(a, b) - blend**2 * (radius / 4)

    form = oval((0, 110, -32), (104, 119, 96))
    for center, radii, softness in (
        ((0, 30, 17), (83, 108, 86), 50),
        ((0, -111, 31), (104, 89, 87), 46),
        ((0, -70, 111), (62, 44, 54), 30),
        ((0, -85, 157), (24, 17, 13), 10),
    ):
        form = join(form, oval(center, radii), softness)

    for sign in (-1, 1):
        form = join(form, oval((sign*53, -76, 59), (54, 51, 59)), 33)
        form = join(form, oval((sign*60, 156, -39), (62, 65, 57)), 35)
        form = join(form, oval((sign*45, 144, 55), (27, 73, 30)), 27)
        form = join(form, oval((sign*48, 212, 71), (37, 23, 39)), 18)
        ear_x = x - sign * (107 + .23 * (y + 104))
        ear = (np.sqrt((ear_x/37)**2 + ((y+104)/80)**2 + ((z-45)/44)**2) - 1) * 37
        form = join(form, ear, 23)

    for angle in np.linspace(.78, 5.73, 16):
        t = (angle-.78)/(5.73-.78)
        radius = 62 - 24*t
        center = (-112 + np.cos(angle)*radius, 56 + np.sin(angle)*radius, -111 + 22*t)
        thickness = 33 - 14*t
        form = join(form, oval(center, (thickness, thickness, thickness)), 14)

    points = []
    for dimension, axis in enumerate(axes):
        direction = np.moveaxis(form, dimension, 0)
        left, right = direction[:-1], direction[1:]
        indices = np.where((left <= 0) != (right <= 0))
        fraction = left[indices] / (left[indices] - right[indices])
        # moveaxis keeps the other axes in their original order.
        order = [dimension] + [i for i in range(3) if i != dimension]
        coords = [axes[d][values] for d, values in zip(order, indices)]
        coords[0] += fraction * (axis[1] - axis[0])
        points.append(np.column_stack([coords[order.index(i)] for i in range(3)]))
    xyz = np.concatenate(points)
    xyz += rng.uniform(-1.6, 1.6, xyz.shape)
    if len(xyz) > 17200:
        xyz = xyz[rng.choice(len(xyz), 17200, replace=False)]
    shoulder = np.array((75, 7, 81))
    marker = xyz[np.argmin(np.sum((xyz - shoulder)**2, axis=1))]
    return xyz, marker


def finish(xyz, rgb):
    x, y, z = xyz.T
    # Local dot colours follow the same rotation as the face.
    face = z > 77
    eye_distance = ((np.abs(x) - 42) / 18)**2 + ((y + 128) / 17)**2
    nose = ((x / 26)**2 + ((y + 85) / 16)**2 < 1) & (z > 148)
    eyes = (eye_distance < 1) & face
    muzzle = (z > 115) & (y > -105) & (np.abs(x) < 64)
    ear_tint = (y > -160) & (y < -32) & (z > 42) & (np.abs(x) > 106)
    rgb[muzzle] = rgb[muzzle]*.64 + np.array((108, 97, 76))
    rgb[ear_tint] = rgb[ear_tint]*.78 + np.array((53, 28, 52))
    rgb[eyes | nose] *= .12
    glint = (((np.abs(x) - 39) / 8)**2 + ((y + 133) / 8)**2 < 1) & face
    rgb[glint] = (240, 240, 250)


def face(layer, project, facing):
    # Soft shadows let the eyes and nose read without drawing a solid mask over the dots.
    visibility = max(0, (facing - .16) / .84)
    if visibility == 0:
        return layer
    features = (
        ((-42, -128, 111), 16, 18),
        ((42, -128, 111), 16, 18),
        ((0, -85, 169), 24, 14),
    )
    mask = Image.new("L", layer.size)
    shadow = ImageDraw.Draw(mask)
    projected = []
    for position, rx, ry in features:
        x, y, _ = project(*(np.asarray(position) * SCALE + OFFSET))
        width = rx * (.45 + .55 * visibility)
        shadow.ellipse((x-width, y-ry, x+width, y+ry), fill=round(207 * visibility))
        projected.append((x, y, width, ry))
    for across in np.linspace(-26, 26, 12):
        curve = (across, -49 - 9 * (across / 26)**2, 151 - .21 * abs(across))
        x, y, _ = project(*(np.asarray(curve) * SCALE + OFFSET))
        shadow.ellipse((x-3, y-3, x+3, y+3), fill=round(165 * visibility))
    layer = ImageChops.multiply(layer, ImageChops.invert(mask.filter(ImageFilter.GaussianBlur(3))).convert("RGB"))

    detail = ImageDraw.Draw(layer)
    for x, y, rx, ry in projected:
        for dx, dy, radius in ((-.27, -.38, 3.7), (-.48, -.20, 1.6)):
            px, py = x + rx * dx, y + ry * dy
            color = tuple(round(v * visibility) for v in (249, 243, 231))
            detail.ellipse((px-radius, py-radius, px+radius, py+radius), fill=color)
    return layer
