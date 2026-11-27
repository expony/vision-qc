"""Realistic synthetic lentil batch generator for instant demo and calibration."""

from __future__ import annotations

import math
from pathlib import Path
from typing import Tuple

import cv2
import numpy as np

from src.qc_engine import BackgroundMode, ProductType


def _draw_lentil(
    canvas: np.ndarray,
    cx: int,
    cy: int,
    radius: int,
    base_bgr: Tuple[int, int, int],
    kind: str,
    rng: np.random.Generator,
) -> None:
    """Draw a single realistic lentil or defect onto canvas."""
    h, w = canvas.shape[:2]
    angle = float(rng.uniform(0, 360))
    axes = (radius, max(4, int(radius * rng.uniform(0.86, 0.98))))

    # Subtle drop shadow
    cv2.ellipse(
        canvas,
        (cx + 2, cy + 2),
        axes,
        angle,
        0,
        360,
        (165, 165, 165) if canvas[0, 0, 0] > 127 else (15, 15, 15),
        -1,
        cv2.LINE_AA,
    )

    if kind == "broken":
        # Half / chipped lentil
        start_a = float(rng.uniform(0, 180))
        cv2.ellipse(
            canvas,
            (cx, cy),
            axes,
            angle,
            start_a,
            start_a + float(rng.uniform(145, 200)),
            base_bgr,
            -1,
            cv2.LINE_AA,
        )
        return

    if kind == "stone":
        # Irregular dark/gray foreign stone
        pts = []
        n_pts = 7
        for i in range(n_pts):
            theta = 2 * math.pi * i / n_pts + rng.uniform(-0.2, 0.2)
            r = radius * rng.uniform(0.65, 1.15)
            pts.append([int(cx + r * math.cos(theta)), int(cy + r * math.sin(theta))])
        stone_color = tuple(int(c) for c in rng.integers(55, 105, size=3))
        cv2.fillPoly(canvas, [np.array(pts, dtype=np.int32)], stone_color, cv2.LINE_AA)
        return

    # Full healthy or spotted or mixed lentil
    cv2.ellipse(canvas, (cx, cy), axes, angle, 0, 360, base_bgr, -1, cv2.LINE_AA)

    # Slight 3D highlight
    hi_color = tuple(min(255, int(c * 1.18)) for c in base_bgr)
    cv2.ellipse(
        canvas,
        (cx - max(1, radius // 5), cy - max(1, radius // 5)),
        (max(2, radius // 2), max(2, radius // 2)),
        angle,
        0,
        360,
        hi_color,
        -1,
        cv2.LINE_AA,
    )

    if kind == "spotted":
        # Dark/moldy spots on surface
        for _ in range(int(rng.integers(2, 5))):
            ox = int(cx + rng.integers(-radius // 2, radius // 2 + 1))
            oy = int(cy + rng.integers(-radius // 2, radius // 2 + 1))
            sr = max(2, int(radius * rng.uniform(0.22, 0.38)))
            spot_col = (28, 30, 35)
            if 0 <= ox < w and 0 <= oy < h:
                cv2.circle(canvas, (ox, oy), sr, spot_col, -1, cv2.LINE_AA)


def generate_sample_batch(
    product: ProductType = "red_lentil",
    background: BackgroundMode = "light",
    total_grains: int = 48,
    seed: int = 42,
) -> np.ndarray:
    """Generate a synthetic 800x560 lentil inspection image with realistic defects."""
    rng = np.random.default_rng(seed)
    w, h = 800, 560

    bg_val = 238 if background != "dark" else 32
    canvas = np.full((h, w, 3), bg_val, dtype=np.uint8)

    # Subtle paper/belt texture
    noise = rng.integers(-6, 7, size=(h, w, 3), dtype=np.int16)
    canvas = np.clip(canvas.astype(np.int16) + noise, 0, 255).astype(np.uint8)

    # Colors in BGR
    if product == "red_lentil":
        healthy_base = (45, 105, 225)   # Warm red-orange lentil
        mixed_base = (55, 128, 105)     # Green lentil mixed in
        base_r = 16
    else:
        healthy_base = (62, 130, 105)   # Olive/sage green lentil
        mixed_base = (45, 105, 225)     # Red lentil mixed in
        base_r = 18

    # Non-overlapping grid-jittered positions
    cols = 8
    rows = 6
    cell_w = (w - 80) // cols
    cell_h = (h - 80) // rows

    positions = []
    for r in range(rows):
        for c in range(cols):
            px = 40 + c * cell_w + cell_w // 2 + int(rng.integers(-12, 13))
            py = 40 + r * cell_h + cell_h // 2 + int(rng.integers(-10, 11))
            positions.append((px, py))

    rng.shuffle(positions)
    positions = positions[:total_grains]

    # Assign realistic defect distribution (~18% defects)
    n_broken = max(2, total_grains // 14)
    n_spotted = max(2, total_grains // 14)
    n_mixed = max(1, total_grains // 20)
    n_stone = max(1, total_grains // 24)

    kinds = (
        ["broken"] * n_broken
        + ["spotted"] * n_spotted
        + ["mixed"] * n_mixed
        + ["stone"] * n_stone
    )
    kinds += ["ok"] * max(0, len(positions) - len(kinds))
    rng.shuffle(kinds)

    for (cx, cy), kind in zip(positions, kinds):
        jitter = rng.integers(-10, 11, size=3)
        if kind == "mixed":
            col = tuple(int(np.clip(c + j, 0, 255)) for c, j in zip(mixed_base, jitter))
        else:
            col = tuple(int(np.clip(c + j, 0, 255)) for c, j in zip(healthy_base, jitter))
        r = int(base_r + rng.integers(-2, 3))
        _draw_lentil(canvas, cx, cy, r, col, kind, rng)

    return canvas


def generate_conveyor_video(
    output_path: str,
    product: ProductType = "red_lentil",
    background: BackgroundMode = "dark",
    num_frames: int = 60,
    fps: int = 15,
    seed: int = 42,
) -> str:
    """Generate a scrolling conveyor-belt MP4 video with lentils and defects."""
    out = Path(output_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    w, h = 800, 560
    strip = generate_sample_batch(
        product=product,
        background=background,
        total_grains=48,
        seed=seed,
    )
    # Tile vertically for seamless conveyor scroll
    tiled = np.vstack([strip, strip])

    fourcc = cv2.VideoWriter_fourcc(*"mp4v")
    writer = cv2.VideoWriter(str(out), fourcc, fps, (w, h))
    step_px = max(4, h // num_frames * 2)
    try:
        for i in range(num_frames):
            y0 = (i * step_px) % h
            frame = tiled[y0 : y0 + h, :]
            writer.write(frame)
    finally:
        writer.release()
    return str(out)
