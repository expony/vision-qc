"""Multi-sheet Excel (.xlsx) report generator for photo and video QC runs."""

from __future__ import annotations

from datetime import datetime
from io import BytesIO
from pathlib import Path
from typing import Any, Dict, List

import pandas as pd

from src.qc_engine import PRODUCT_LABELS, ProductType, QCResult


def _autosize_columns(writer: pd.ExcelWriter) -> None:
    """Adjust column widths cleanly for all sheets in an openpyxl workbook."""
    for sheet_name, ws in writer.sheets.items():
        for col in ws.columns:
            max_len = 0
            col_letter = col[0].column_letter
            for cell in col:
                val = "" if cell.value is None else str(cell.value)
                if len(val) > max_len:
                    max_len = len(val)
            ws.column_dimensions[col_letter].width = min(48, max(12, max_len + 3))


def build_photo_excel_bytes(
    result: QCResult,
    product: ProductType,
    source_name: str = "photo",
) -> bytes:
    """Create a 2-sheet Excel workbook (Ozet + Tane_Detay) and return bytes."""
    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    product_label = PRODUCT_LABELS.get(product, product)
    summary_rows = [
        {"Parametre": "Tarih / Saat", "Değer": now_str},
        {"Parametre": "Kaynak", "Değer": source_name},
        {"Parametre": "Seçili Ürün Profili", "Değer": product_label},
        {"Parametre": "Toplam Tane", "Değer": result.total_count},
        {"Parametre": "Sağlam (OK)", "Değer": result.ok_count},
        {"Parametre": "Kusurlu (REJECT)", "Değer": result.defect_count},
        {"Parametre": "Saflık Oranı (%)", "Değer": round(result.purity_pct, 2)},
        {"Parametre": "İşlem Süresi (ms)", "Değer": round(result.process_time_ms, 2)},
    ]
    for cls_name, cnt in result.breakdown.items():
        summary_rows.append({"Parametre": f"Sınıf: {cls_name}", "Değer": cnt})

    summary_df = pd.DataFrame(summary_rows)
    detail_df = result.to_dataframe()
    detail_df.insert(0, "Ürün Profili", product_label)

    buf = BytesIO()
    with pd.ExcelWriter(buf, engine="openpyxl") as writer:
        summary_df.to_excel(writer, sheet_name="Ozet", index=False)
        detail_df.to_excel(writer, sheet_name="Tane_Detay", index=False)
        _autosize_columns(writer)
    return buf.getvalue()


def build_video_excel_bytes(
    frame_summaries: List[Dict[str, Any]],
    all_detections: List[Dict[str, Any]],
    product: ProductType,
    source_name: str = "video",
) -> bytes:
    """Create a 3-sheet Excel workbook for video QC runs."""
    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    product_label = PRODUCT_LABELS.get(product, product)
    frames_df = pd.DataFrame(frame_summaries)
    det_df = pd.DataFrame(all_detections)

    if not frames_df.empty and "Ürün Profili" not in frames_df.columns:
        frames_df.insert(0, "Ürün Profili", product_label)
    if not det_df.empty and "Ürün Profili" not in det_df.columns:
        det_df.insert(0, "Ürün Profili", product_label)

    total_frames = len(frames_df)
    total_det = int(frames_df["Toplam"].sum()) if not frames_df.empty else 0
    total_ok = int(frames_df["OK"].sum()) if not frames_df.empty else 0
    total_defect = int(frames_df["Kusurlu"].sum()) if not frames_df.empty else 0
    avg_purity = float(frames_df["Saflık (%)"].mean()) if not frames_df.empty else 100.0
    avg_ms = float(frames_df["Süre (ms)"].mean()) if not frames_df.empty else 0.0

    overview_rows = [
        {"Parametre": "Tarih / Saat", "Değer": now_str},
        {"Parametre": "Video Kaynağı", "Değer": source_name},
        {"Parametre": "Seçili Ürün Profili", "Değer": product_label},
        {"Parametre": "İşlenen Kare Sayısı", "Değer": total_frames},
        {"Parametre": "Toplam Tane Gözlemi", "Değer": total_det},
        {"Parametre": "Toplam OK Gözlemi", "Değer": total_ok},
        {"Parametre": "Toplam Kusurlu (REJECT)", "Değer": total_defect},
        {"Parametre": "Ortalama Saflık (%)", "Değer": round(avg_purity, 2)},
        {"Parametre": "Ortalama Kare Süresi (ms)", "Değer": round(avg_ms, 2)},
    ]

    if not det_df.empty and "Durum" in det_df.columns:
        counts = det_df["Durum"].value_counts().to_dict()
        for cls_name, cnt in counts.items():
            overview_rows.append({"Parametre": f"Toplam {cls_name}", "Değer": int(cnt)})

    overview_df = pd.DataFrame(overview_rows)

    buf = BytesIO()
    with pd.ExcelWriter(buf, engine="openpyxl") as writer:
        overview_df.to_excel(writer, sheet_name="Video_Ozet", index=False)
        frames_df.to_excel(writer, sheet_name="Kare_Bazli_Ozet", index=False)
        det_df.to_excel(writer, sheet_name="Tum_Kare_Tespitleri", index=False)
        _autosize_columns(writer)
    return buf.getvalue()


def save_report_to_disk(excel_bytes: bytes, prefix: str, reports_dir: str = "reports") -> Path:
    """Persist Excel report bytes under reports/ with a timestamped filename."""
    out_dir = Path(reports_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    out_path = out_dir / f"{prefix}_{ts}.xlsx"
    out_path.write_bytes(excel_bytes)
    return out_path
