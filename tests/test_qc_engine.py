"""Smoke tests for Akyurek SmartSort AI QC engine."""

from io import BytesIO

import openpyxl

from src.excel_reporter import build_photo_excel_bytes, build_video_excel_bytes
from src.qc_engine import QCConfig, analyze_image
from src.sample_generator import generate_sample_batch


def run_smoke_tests() -> None:
    last_res = None
    for product in ("red_lentil", "green_lentil"):
        for bg in ("light", "dark"):
            img = generate_sample_batch(product=product, background=bg, total_grains=48, seed=42)
            cfg = QCConfig(product=product, background=bg)
            res = analyze_image(img, cfg)
            last_res = res
            assert res.total_count >= 35, f"Too few grains detected for {product}/{bg}: {res.total_count}"
            assert res.defect_count >= 3, f"Expected defects for {product}/{bg}, got {res.defect_count}"
            assert res.ok_count >= 25, f"Expected healthy grains for {product}/{bg}, got {res.ok_count}"
            df = res.to_dataframe()
            assert len(df) == res.total_count
            print(
                f"[PASS] {product:12s} | bg={bg:5s} | total={res.total_count} "
                f"| ok={res.ok_count} | defect={res.defect_count} "
                f"| purity={res.purity_pct:.1f}% | time={res.process_time_ms:.1f}ms"
            )
            print("       breakdown:", res.breakdown)

    # Verify photo and video Excel workbooks
    photo_xlsx = build_photo_excel_bytes(last_res, product="green_lentil", source_name="smoke_test")
    wb_photo = openpyxl.load_workbook(BytesIO(photo_xlsx))
    assert wb_photo.sheetnames == ["Ozet", "Tane_Detay"]
    ws_detail = wb_photo["Tane_Detay"]
    assert ws_detail.cell(row=1, column=1).value == "Ürün Profili"
    assert ws_detail.cell(row=2, column=1).value == "Yeşil Mercimek"

    video_xlsx = build_video_excel_bytes(
        frame_summaries=[
            {"Kare No": 1, "Zaman (sn)": 0.0, "Toplam": 48, "OK": 39, "Kusurlu": 9, "Saflık (%)": 81.2, "Süre (ms)": 45.0}
        ],
        all_detections=[
            {"Kare No": 1, "Zaman (sn)": 0.0, "Tane ID": 1, "Durum": "OK", "Karar": "OK"}
        ],
        product="green_lentil",
        source_name="smoke_video.mp4",
    )
    wb_video = openpyxl.load_workbook(BytesIO(video_xlsx))
    assert wb_video.sheetnames == ["Video_Ozet", "Kare_Bazli_Ozet", "Tum_Kare_Tespitleri"]
    print("[PASS] Excel reporters verified (photo + video .xlsx sheets)")


if __name__ == "__main__":
    run_smoke_tests()
