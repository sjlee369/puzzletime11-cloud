"""Model registry and deterministic surface point clouds for SDF episodes."""
import os
from importlib import import_module

import numpy as np

MODEL_NAMES = (
    "dino", "penguin", "rabbit", "whale", "owl", "turtle", "bear", "fox", "duck",
    "elephant", "giraffe", "snail", "deer", "squirrel", "frog",
    "chair", "car", "airplane", "rocket",
    "snowman", "ballerina", "octopus", "sailboat",
)


def load_model(name):
    if name not in MODEL_NAMES:
        raise ValueError(f"Unknown puzzle model {name!r}. Choose from {', '.join(MODEL_NAMES)}.")
    return import_module(f"{name}_model")


def surface(rng, count=28000, grid=4.4, *, model=None):
    if model is None:
        model = load_model(os.environ.get("PUZZLE_MODEL", "dino"))
    parts = []
    total = 0
    (x0, x1), (y0, y1), (z0, z1) = model.BOUNDS
    eye = np.eye(3)
    while total < count * 2.2:
        p = np.stack([rng.uniform(x0, x1, 400000), rng.uniform(y0, y1, 400000), rng.uniform(z0, z1, 400000)], 1)
        p = p[np.abs(model.sdf(p)) < 5]
        for _ in range(4):
            g = np.stack([(model.sdf(p + eye[i]) - model.sdf(p - eye[i])) / 2 for i in range(3)], 1)
            p = p - (model.sdf(p) / np.maximum((g * g).sum(1), .05))[:, None] * g
        p = p[np.abs(model.sdf(p)) < .6]
        parts.append(p)
        total += len(p)
    xyz = np.concatenate(parts)
    weight = getattr(model, "surface_weight", None)
    if weight is None:
        xyz = xyz[rng.permutation(len(xyz))]
    else:
        # Weighted random order preserves grid spacing while preferring denser regions.
        order = np.argsort(rng.exponential(size=len(xyz)) / weight(xyz))
        xyz = xyz[order]
    # Compact models can occupy too few cells at the starting resolution.
    while True:
        cell = np.floor(xyz / grid).astype(np.int64)
        _, keep = np.unique(cell, axis=0, return_index=True)
        if len(keep) >= count:
            return xyz[np.sort(keep)[:count]]
        grid *= .85


def points(plan):
    kind = plan["detail"]
    model = load_model(kind)
    rng = np.random.default_rng(plan["seed"])
    xyz = surface(rng, model=model)
    white, accent = np.array((236, 243, 255)), np.array(plan["color"])
    tint = rng.choice((.05, .21, .69), len(xyz), p=(.62, .22, .16))[:, None]
    lum = rng.uniform(.50, 1.0, (len(xyz), 1))
    radii = rng.uniform(.89, 1.40, len(xyz))
    spark = rng.random(len(xyz)) < .03
    radii[spark] += .8
    lum[spark] += .25
    rgb = ((white + (accent - white) * tint) * lum).astype(np.float32)
    target = np.array(model.MARKER_TARGET, float)
    marker = xyz[np.argmin(((xyz - target) ** 2).sum(1))]
    center = np.array(model.CENTER, float)
    print(len(xyz), "points")
    return xyz - center, rgb, radii, tuple(marker - center), kind
