"""Hybrid Computer Vision & AI Quality Control Engine for Red & Green Lentils."""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Dict, List, Literal, Tuple

import cv2
import numpy as np
import pandas as pd

ProductType = Literal["red_lentil", "green_lentil"]
BackgroundMode = Literal["auto", "light", "dark"]

CLASS_COLORS_BGR: Dict[str, Tuple[int, int, int]] = {
    "OK": (60, 200, 80),           # Green
    "Kırık / Ezilmiş": (50, 60, 235),   # Red
    "Lekeli / Renk Bozuk": (0, 155, 255), # Orange
    "Yabancı / Karışım": (210, 60, 210),  # Magenta
}

PRODUCT_LABELS: Dict[ProductType, str] = {
    "red_lentil": "Kırmızı Mercimek",
    "green_lentil": "Yeşil Mercimek",
}


@dataclass
class QCConfig:
    """Configurable tolerances and virtual ejector settings."""

    product: ProductType = "red_lentil"
    background: BackgroundMode = "auto"
    color_tolerance: float = 28.0       # Lab Delta-E / color distance threshold
    min_circularity: float = 0.72       # Below this -> broken/chipped
    min_solidity: float = 0.86          # Below this -> irregular/broken
    area_ratio_min: float = 0.45        # Relative to batch median area
    area_ratio_max: float = 2.10        # Relative to batch median area
    dark_spot_threshold: float = 0.18   # Fraction of dark/spotted pixels inside grain
    num_air_valves: int = 16            # Simulated Color Sorter ejector channels
    show_valve_grid: bool = True
    min_grain_area_px: int = 80         # Noise filter


@dataclass
class GrainDetection:
    """Single detected grain or foreign object with QC decision."""

    grain_id: int
    bbox: Tuple[int, int, int, int]  # x, y, w, h
    center: Tuple[int, int]
    area_px: float
    circularity: float
    solidity: float
    color_delta: float
    dark_spot_ratio: float
    hue_mean: float
    sat_mean: float
    val_mean: float
    label: str
    is_defect: bool
    confidence: float
    valve_channel: int
    eject_duration_ms: float
    reason: str


@dataclass
class QCResult:
    """Aggregated inspection result for one frame/image."""

    annotated_bgr: np.ndarray
    mask: np.ndarray
    detections: List[GrainDetection] = field(default_factory=list)
    total_count: int = 0
    ok_count: int = 0
    defect_count: int = 0
    purity_pct: float = 100.0
    process_time_ms: float = 0.0
    breakdown: Dict[str, int] = field(default_factory=dict)

    def to_dataframe(self) -> pd.DataFrame:
        """Return per-grain inspection records as a DataFrame."""
        if not self.detections:
            return pd.DataFrame(
                columns=[
                    "Tane ID",
                    "Durum",
                    "Karar",
                    "Güven (%)",
                    "Valf Kanalı",
                    "Üfleme (ms)",
                    "Alan (px)",
                    "Dairesellik",
                    "Renk Sapması",
                    "Leke Oranı (%)",
                    "Açıklama",
                ]
            )
        rows = [
            {
                "Tane ID": d.grain_id,
                "Durum": d.label,
                "Karar": "REJECT" if d.is_defect else "OK",
                "Güven (%)": round(d.confidence * 100, 1),
                "Valf Kanalı": f"CH-{d.valve_channel:02d}" if d.is_defect else "-",
                "Üfleme (ms)": round(d.eject_duration_ms, 1) if d.is_defect else 0.0,
                "Alan (px)": int(round(d.area_px)),
                "Dairesellik": round(d.circularity, 2),
                "Renk Sapması": round(d.color_delta, 1),
                "Leke Oranı (%)": round(d.dark_spot_ratio * 100, 1),
                "Açıklama": d.reason,
            }
            for d in self.detections
        ]
        return pd.DataFrame(rows)


def _detect_background_polarity(gray: np.ndarray, mode: BackgroundMode) -> str:
    """Determine whether the background is light (e.g. white paper) or dark (belt)."""
    if mode in ("light", "dark"):
        return mode
    h, w = gray.shape
    border = np.concatenate(
        [gray[0, :], gray[-1, :], gray[:, 0], gray[:, -1]]
    )
    return "light" if float(np.median(border)) > 127.0 else "dark"


def _segment_grains(bgr: np.ndarray, cfg: QCConfig) -> Tuple[np.ndarray, List[np.ndarray]]:
    """Segment individual grains from background and split touching grain clusters."""
    h, w = bgr.shape[:2]
    gray = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY)
    blurred = cv2.GaussianBlur(gray, (5, 5), 0)
    polarity = _detect_background_polarity(blurred, cfg.background)

    hsv = cv2.cvtColor(bgr, cv2.COLOR_BGR2HSV)
    sat = hsv[:, :, 1]

    if polarity == "light":
        # Colored grains have strong saturation; dark/pale defects differ from paper brightness
        _, sat_mask = cv2.threshold(sat, 30, 255, cv2.THRESH_BINARY)
        bg_med = float(np.median(np.concatenate([blurred[0, :], blurred[-1, :], blurred[:, 0], blurred[:, -1]])))
        dark_thresh = max(30, int(bg_med * 0.70))
        _, dark_mask = cv2.threshold(blurred, dark_thresh, 255, cv2.THRESH_BINARY_INV)
        binary = cv2.bitwise_or(sat_mask, dark_mask)
    else:
        _, binary = cv2.threshold(blurred, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
        _, sat_mask = cv2.threshold(sat, 38, 255, cv2.THRESH_BINARY)
        binary = cv2.bitwise_or(binary, sat_mask)

    kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (3, 3))
    clean = cv2.morphologyEx(binary, cv2.MORPH_OPEN, kernel, iterations=2)
    clean = cv2.morphologyEx(clean, cv2.MORPH_CLOSE, kernel, iterations=1)

    # Distance transform + local maxima peak detection so isolated grains and touching clusters both split
    dist = cv2.distanceTransform(clean, cv2.DIST_L2, 5)
    dist_smooth = cv2.GaussianBlur(dist, (5, 5), 0)

    # Estimate minimum peak separation relative to image resolution
    peak_k = max(9, min(21, int(min(h, w) / 55) | 1))
    peak_kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (peak_k, peak_k))
    local_max = (dist_smooth == cv2.dilate(dist_smooth, peak_kernel)) & (dist_smooth >= 3.0)
    sure_fg = np.uint8(local_max) * 255
    sure_fg = cv2.dilate(sure_fg, kernel, iterations=1)

    sure_bg = cv2.dilate(clean, kernel, iterations=2)
    unknown = cv2.subtract(sure_bg, sure_fg)

    num_markers, markers = cv2.connectedComponents(sure_fg)
    markers = markers + 1
    markers[unknown == 255] = 0
    markers = cv2.watershed(bgr.copy(), markers)

    contours: List[np.ndarray] = []
    max_area = 0.08 * h * w
    for marker_id in range(2, num_markers + 1):
        component_mask = np.uint8(markers == marker_id) * 255
        # Keep only pixels that actually belong to the foreground mask
        component_mask = cv2.bitwise_and(component_mask, clean)
        cnts, _ = cv2.findContours(
            component_mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE
        )
        for c in cnts:
            area = cv2.contourArea(c)
            if not (cfg.min_grain_area_px <= area <= max_area):
                continue
            bx, by, bw, bh = cv2.boundingRect(c)
            # Exclude border-touching objects (table edges, shadows, half-cut grains)
            if bx <= 4 or by <= 4 or (bx + bw) >= (w - 4) or (by + bh) >= (h - 4):
                continue
            contours.append(c)

    # Fallback to direct contours if watershed yielded nothing
    if not contours:
        cnts, _ = cv2.findContours(clean, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        for c in cnts:
            area = cv2.contourArea(c)
            if not (cfg.min_grain_area_px <= area <= max_area):
                continue
            bx, by, bw, bh = cv2.boundingRect(c)
            # Exclude border-touching objects (table edges, shadows, half-cut grains)
            if bx <= 4 or by <= 4 or (bx + bw) >= (w - 4) or (by + bh) >= (h - 4):
                continue
            contours.append(c)

    return clean, contours


def _hue_matches_product(
    hue: float, sat: float, val: float, lab_a: float, product: ProductType
) -> bool:
    """Check whether mean HSV + CIE-Lab a* falls within expected healthy lentil spectrum."""
    if sat < 35 or val < 50:
        return False
    if product == "red_lentil":
        # Red/orange lentils: warm hue + strong positive CIE-Lab a* (redness)
        return ((0 <= hue <= 14) or (165 <= hue <= 179)) and lab_a >= 138.0
    # Green lentils (olive/khaki/sage): hue 12..68 and low/moderate CIE-Lab a*
    return (12 <= hue <= 68) and lab_a <= 137.0


def _classify_grain(
    area: float,
    circularity: float,
    solidity: float,
    color_delta: float,
    dark_spot_ratio: float,
    hue: float,
    sat: float,
    val: float,
    lab_a: float,
    median_area: float,
    cfg: QCConfig,
) -> Tuple[str, bool, float, str]:
    """Classify a single grain into OK or one of three industrial defect classes."""
    area_ratio = area / max(median_area, 1.0)
    hue_ok = _hue_matches_product(hue, sat, val, lab_a, cfg.product)

    # 1. Foreign material / wrong product mix (e.g., green lentil in red batch, stone, debris)
    if not hue_ok:
        conf = min(0.99, 0.78 + color_delta / 120.0)
        return "Yabancı / Karışım", True, conf, "Renk spektrumu ürün profili dışında (taş/karışım)"

    if area_ratio > cfg.area_ratio_max:
        conf = min(0.97, 0.70 + (area_ratio - cfg.area_ratio_max) * 0.2)
        return "Yabancı / Karışım", True, conf, f"Anormal büyük nesne (Oran: {area_ratio:.2f}x)"

    # 2. Spotted / discolored / moldy
    if dark_spot_ratio > cfg.dark_spot_threshold or color_delta > cfg.color_tolerance:
        severity = max(
            dark_spot_ratio / max(cfg.dark_spot_threshold, 1e-3),
            color_delta / max(cfg.color_tolerance, 1e-3),
        )
        conf = min(0.98, 0.68 + 0.15 * severity)
        reason = (
            f"Yüzey lekesi %{dark_spot_ratio * 100:.0f}"
            if dark_spot_ratio > cfg.dark_spot_threshold
            else f"Renk sapması ΔE={color_delta:.1f}"
        )
        return "Lekeli / Renk Bozuk", True, conf, reason

    # 3. Broken / chipped / crushed
    if (
        circularity < cfg.min_circularity
        or solidity < cfg.min_solidity
        or area_ratio < cfg.area_ratio_min
    ):
        reasons = []
        if circularity < cfg.min_circularity:
            reasons.append(f"dairesellik {circularity:.2f}")
        if solidity < cfg.min_solidity:
            reasons.append(f"bütünlük {solidity:.2f}")
        if area_ratio < cfg.area_ratio_min:
            reasons.append(f"küçük parça ({area_ratio:.2f}x)")
        conf = min(0.96, 0.70 + (1.0 - circularity) * 0.5)
        return "Kırık / Ezilmiş", True, conf, "Form bozukluğu: " + ", ".join(reasons)

    # 4. Healthy OK grain
    margin = max(0.0, 1.0 - (color_delta / max(cfg.color_tolerance, 1.0)))
    conf = min(0.99, 0.80 + 0.18 * margin)
    return "OK", False, conf, "Standartlara uygun"


def analyze_image(bgr: np.ndarray, cfg: QCConfig | None = None) -> QCResult:
    """Run full segmentation, feature extraction, AI/CV QC classification, and annotation."""
    t0 = time.perf_counter()
    if cfg is None:
        cfg = QCConfig()

    h, w = bgr.shape[:2]
    mask, contours = _segment_grains(bgr, cfg)

    lab = cv2.cvtColor(bgr, cv2.COLOR_BGR2LAB).astype(np.float32)
    hsv = cv2.cvtColor(bgr, cv2.COLOR_BGR2HSV).astype(np.float32)

    raw_features = []
    for cnt in contours:
        area = float(cv2.contourArea(cnt))
        perimeter = float(cv2.arcLength(cnt, True))
        if perimeter <= 0:
            continue
        circularity = float(4.0 * np.pi * area / (perimeter * perimeter))
        hull = cv2.convexHull(cnt)
        hull_area = float(cv2.contourArea(hull))
        solidity = float(area / hull_area) if hull_area > 0 else 0.0

        x, y, bw, bh = cv2.boundingRect(cnt)
        roi_mask = np.zeros((bh, bw), dtype=np.uint8)
        shifted_cnt = cnt - np.array([[x, y]])
        cv2.drawContours(roi_mask, [shifted_cnt], -1, 255, -1)

        roi_lab = lab[y : y + bh, x : x + bw]
        roi_hsv = hsv[y : y + bh, x : x + bw]

        pixels_lab = roi_lab[roi_mask == 255]
        pixels_hsv = roi_hsv[roi_mask == 255]
        if len(pixels_lab) == 0:
            continue

        mean_lab = np.mean(pixels_lab, axis=0)
        mean_hsv = np.mean(pixels_hsv, axis=0)

        # Dark/moldy spot ratio: pixels significantly darker than the grain's own 75th percentile V
        v_vals = pixels_hsv[:, 2]
        v_ref = float(np.percentile(v_vals, 75))
        dark_pixels = np.sum((v_vals < max(45.0, v_ref * 0.58)))
        dark_spot_ratio = float(dark_pixels / len(v_vals))

        raw_features.append(
            {
                "cnt": cnt,
                "bbox": (x, y, bw, bh),
                "center": (x + bw // 2, y + bh // 2),
                "area": area,
                "circularity": circularity,
                "solidity": solidity,
                "mean_lab": mean_lab,
                "mean_hsv": mean_hsv,
                "dark_spot_ratio": dark_spot_ratio,
            }
        )

    # Batch-adaptive reference using healthy-candidate grains
    if raw_features:
        matching_feats = [
            f
            for f in raw_features
            if _hue_matches_product(
                float(f["mean_hsv"][0]),
                float(f["mean_hsv"][1]),
                float(f["mean_hsv"][2]),
                float(f["mean_lab"][1]),
                cfg.product,
            )
        ]
        if matching_feats:
            median_area = float(np.median([f["area"] for f in matching_feats]))
            ref_lab = np.median(np.array([f["mean_lab"] for f in matching_feats]), axis=0)
        else:
            median_area = float(np.median([f["area"] for f in raw_features]))
            ref_lab = np.median(np.array([f["mean_lab"] for f in raw_features]), axis=0)
    else:
        median_area = 1.0
        ref_lab = np.array([128.0, 128.0, 128.0])

    annotated = bgr.copy()

    # Draw simulated Color Sorter air-valve channels
    if cfg.show_valve_grid and cfg.num_air_valves > 1:
        channel_w = w / cfg.num_air_valves
        for ch in range(1, cfg.num_air_valves):
            cx = int(round(ch * channel_w))
            cv2.line(annotated, (cx, 0), (cx, h), (70, 70, 70), 1, cv2.LINE_AA)

    detections: List[GrainDetection] = []
    breakdown: Dict[str, int] = {
        "OK": 0,
        "Kırık / Ezilmiş": 0,
        "Lekeli / Renk Bozuk": 0,
        "Yabancı / Karışım": 0,
    }

    # Sort top-to-bottom, left-to-right for stable IDs
    raw_features.sort(key=lambda f: (f["center"][1] // 30, f["center"][0]))

    for idx, feat in enumerate(raw_features, start=1):
        color_delta = float(np.linalg.norm(feat["mean_lab"] - ref_lab))
        hue_m, sat_m, val_m = [float(v) for v in feat["mean_hsv"]]

        label, is_defect, conf, reason = _classify_grain(
            area=feat["area"],
            circularity=feat["circularity"],
            solidity=feat["solidity"],
            color_delta=color_delta,
            dark_spot_ratio=feat["dark_spot_ratio"],
            hue=hue_m,
            sat=sat_m,
            val=val_m,
            lab_a=float(feat["mean_lab"][1]),
            median_area=median_area,
            cfg=cfg,
        )

        cx, cy = feat["center"]
        valve_channel = min(
            cfg.num_air_valves,
            max(1, int(cx / max(w, 1) * cfg.num_air_valves) + 1),
        )
        eject_ms = 3.5 + min(4.5, feat["area"] / max(median_area, 1.0) * 1.8) if is_defect else 0.0

        det = GrainDetection(
            grain_id=idx,
            bbox=feat["bbox"],
            center=feat["center"],
            area_px=feat["area"],
            circularity=feat["circularity"],
            solidity=feat["solidity"],
            color_delta=color_delta,
            dark_spot_ratio=feat["dark_spot_ratio"],
            hue_mean=hue_m,
            sat_mean=sat_m,
            val_mean=val_m,
            label=label,
            is_defect=is_defect,
            confidence=conf,
            valve_channel=valve_channel,
            eject_duration_ms=eject_ms,
            reason=reason,
        )
        detections.append(det)
        breakdown[label] = breakdown.get(label, 0) + 1

        # Draw bounding box and tag
        color = CLASS_COLORS_BGR.get(label, (255, 255, 255))
        x, y, bw, bh = feat["bbox"]
        thickness = 2 if is_defect else 1
        cv2.rectangle(annotated, (x, y), (x + bw, y + bh), color, thickness)

        if is_defect:
            tag = f"#{idx} CH{valve_channel:02d}"
            cv2.putText(
                annotated,
                tag,
                (x, max(14, y - 4)),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.42,
                color,
                1,
                cv2.LINE_AA,
            )

    total = len(detections)
    ok_count = breakdown["OK"]
    defect_count = total - ok_count
    purity = (ok_count / total * 100.0) if total > 0 else 100.0
    elapsed_ms = (time.perf_counter() - t0) * 1000.0

    return QCResult(
        annotated_bgr=annotated,
        mask=mask,
        detections=detections,
        total_count=total,
        ok_count=ok_count,
        defect_count=defect_count,
        purity_pct=purity,
        process_time_ms=elapsed_ms,
        breakdown=breakdown,
    )
