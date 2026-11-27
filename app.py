"""Akyurek SmartSort AI — Industrial Optical Quality Control Dashboard."""

from __future__ import annotations

import tempfile
from pathlib import Path

import cv2
import numpy as np
import pandas as pd
import streamlit as st

from src.excel_reporter import (
    build_photo_excel_bytes,
    build_video_excel_bytes,
    save_report_to_disk,
)
from src.qc_engine import PRODUCT_LABELS, QCConfig, analyze_image
from src.sample_generator import generate_sample_batch

st.set_page_config(
    page_title="Optik Kalite Mercimek Kontrol Sistemi",
    page_icon="🔬",
    layout="wide",
    initial_sidebar_state="expanded",
)

# Subtle industrial styling
st.markdown(
    """
    <style>
    .block-container { padding-top: 1.5rem; padding-bottom: 2rem; }
    .kpi-card {
        background: #111827;
        border: 1px solid #1f2937;
        border-radius: 10px;
        padding: 14px 16px;
        text-align: center;
    }
    .kpi-label { font-size: 0.82rem; color: #9ca3af; margin-bottom: 4px; }
    .kpi-value { font-size: 1.65rem; font-weight: 700; color: #f9fafb; }
    </style>
    """,
    unsafe_allow_html=True,
)


def _load_image_from_upload(uploaded_file) -> np.ndarray | None:
    """Decode uploaded image bytes into BGR numpy array."""
    file_bytes = np.asarray(bytearray(uploaded_file.read()), dtype=np.uint8)
    img = cv2.imdecode(file_bytes, cv2.IMREAD_COLOR)
    return img


def _render_kpis(result) -> None:
    """Render top industrial KPI cards."""
    c1, c2, c3, c4, c5 = st.columns(5)
    cards = [
        (c1, "Toplam Tane", f"{result.total_count}"),
        (c2, "Sağlam (OK)", f"{result.ok_count}"),
        (c3, "Kusurlu (REJECT)", f"{result.defect_count}"),
        (c4, "Saflık Oranı", f"%{result.purity_pct:.1f}"),
        (c5, "İşlem Süresi", f"{result.process_time_ms:.1f} ms"),
    ]
    for col, label, val in cards:
        with col:
            st.markdown(
                f"""
                <div class="kpi-card">
                    <div class="kpi-label">{label}</div>
                    <div class="kpi-value">{val}</div>
                </div>
                """,
                unsafe_allow_html=True,
            )


def main() -> None:
    st.title("Optik Kalite Mercimek Kontrol Sistemi")
    st.caption(
        "Bakliyat & Tahıl İşleme Hatları İçin Gerçek Zamanlı Görüntü İşleme ve "
        "Hava Valfi Ayıklama Simülatörü (PoC)"
    )

    # Sidebar configuration
    with st.sidebar:
        st.header("Hat & Kalibrasyon Ayarları")
        product = st.selectbox(
            "Ürün Profili",
            options=["red_lentil", "green_lentil"],
            format_func=lambda k: PRODUCT_LABELS[k],
        )
        background = st.selectbox(
            "Zemin Tipi",
            options=["auto", "light", "dark"],
            format_func=lambda k: {
                "auto": "Otomatik Algıla",
                "light": "Açık Zemin (Beyaz Kâğıt)",
                "dark": "Koyu Zemin (Konveyör Bant)",
            }[k],
        )

        st.divider()
        st.subheader("AI / Görüntü İşleme Toleransları")
        color_tol = st.slider("Renk Sapma Eşiği (ΔE)", 12.0, 55.0, 28.0, 1.0)
        min_circ = st.slider("Min. Dairesellik (Kırık Eşiği)", 0.45, 0.90, 0.72, 0.02)
        dark_spot = st.slider("Maks. Leke Oranı", 0.05, 0.45, 0.18, 0.01)
        min_area = st.slider("Min. Tane Alanı (px)", 30, 500, 80, 10)

        st.divider()
        st.subheader("Color Sorter Donanım Simülasyonu")
        num_valves = st.slider("Hava Valfi Kanal Sayısı", 8, 32, 16, 4)
        show_grid = st.checkbox("Valf Kanallarını Göster", value=True)

    cfg = QCConfig(
        product=product,
        background=background,
        color_tolerance=color_tol,
        min_circularity=min_circ,
        dark_spot_threshold=dark_spot,
        num_air_valves=num_valves,
        show_valve_grid=show_grid,
        min_grain_area_px=min_area,
    )

    # Input mode selector
    mode = st.radio(
        "Görüntü Kaynağı Seçin",
        options=["Hazır Demo Senaryosu", "Fotoğraf Yükle (Kendi Çekimin)", "Video Akışı (MP4)"],
        horizontal=True,
    )

    input_bgr: np.ndarray | None = None

    if mode == "Hazır Demo Senaryosu":
        col_a, col_b = st.columns([1, 3])
        with col_a:
            seed = st.number_input("Numune Parti No (Seed)", min_value=1, max_value=999, value=42)
            sample_bg = "dark" if background == "dark" else "light"
        input_bgr = generate_sample_batch(
            product=product,
            background=sample_bg,
            total_grains=48,
            seed=int(seed),
        )

    elif mode == "Fotoğraf Yükle (Kendi Çekimin)":
        st.info(
            "İpucu: Evdeki kırmızı veya yeşil mercimeği beyaz bir A4 kâğıt üzerine tek kat "
            "serip üstten net fotoğraf çekerek yükleyebilirsin."
        )
        uploaded = st.file_uploader(
            "Mercimek Fotoğrafı Seçin (JPG / PNG)",
            type=["jpg", "jpeg", "png", "webp"],
        )
        if uploaded is not None:
            input_bgr = _load_image_from_upload(uploaded)
            if input_bgr is not None and max(input_bgr.shape[:2]) > 800:
                scale = 800.0 / max(input_bgr.shape[:2])
                input_bgr = cv2.resize(
                    input_bgr, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA
                )

    else:
        col_v1, col_v2 = st.columns([2, 1])
        with col_v1:
            video_file = st.file_uploader(
                "Konveyör / Masaüstü Test Videosu Yükleyin (MP4 / AVI / MOV)",
                type=["mp4", "avi", "mov"],
            )
        with col_v2:
            use_sample_vid = st.checkbox("Hazır Konveyör Videosu Kullan", value=video_file is None)
            frame_stride = st.slider("Kare Atlama (Hız)", 1, 5, 2)

        tmp_path: str | None = None
        if video_file is not None:
            with tempfile.NamedTemporaryFile(delete=False, suffix=Path(video_file.name).suffix) as tmp:
                tmp.write(video_file.read())
                tmp_path = tmp.name
        elif use_sample_vid:
            sample_vid_path = Path("samples") / f"conveyor_{product}.mp4"
            sample_vid_path.parent.mkdir(parents=True, exist_ok=True)
            if not sample_vid_path.exists():
                from src.sample_generator import generate_conveyor_video

                sample_bg = "light" if background == "light" else "dark"
                generate_conveyor_video(
                    str(sample_vid_path),
                    product=product,
                    background=sample_bg,
                    num_frames=45,
                    fps=15,
                )
            tmp_path = str(sample_vid_path)

        if tmp_path is not None:
            cap = cv2.VideoCapture(tmp_path)
            total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT)) or 1
            vid_fps = float(cap.get(cv2.CAP_PROP_FPS)) or 15.0
            vid_name = video_file.name if video_file is not None else Path(tmp_path).name
            play_live = st.button("Canlı Konveyör Akışını Oynat & Analiz Et", type="primary")

            if play_live:
                kpi_placeholder = st.empty()
                frame_placeholder = st.empty()
                prog = st.progress(0)
                idx = 0
                frame_summaries = []
                all_detections = []

                while cap.isOpened():
                    ok, frame = cap.read()
                    if not ok:
                        break
                    if idx % frame_stride == 0:
                        if max(frame.shape[:2]) > 800:
                            scale = 800.0 / max(frame.shape[:2])
                            frame = cv2.resize(
                                frame, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA
                            )
                        res = analyze_image(frame, cfg)
                        with kpi_placeholder.container():
                            _render_kpis(res)
                        combined = np.hstack([frame, res.annotated_bgr])
                        frame_placeholder.image(
                            cv2.cvtColor(combined, cv2.COLOR_BGR2RGB),
                            caption=f"Kare {idx + 1}/{total_frames} — Sol: Orijinal | Sağ: AI Tespit & Valf Haritası",
                            use_container_width=True,
                        )

                        time_sec = round(idx / max(vid_fps, 1.0), 2)
                        frame_summaries.append(
                            {
                                "Kare No": idx + 1,
                                "Zaman (sn)": time_sec,
                                "Toplam": res.total_count,
                                "OK": res.ok_count,
                                "Kusurlu": res.defect_count,
                                "Kırık / Ezilmiş": res.breakdown.get("Kırık / Ezilmiş", 0),
                                "Lekeli / Renk Bozuk": res.breakdown.get("Lekeli / Renk Bozuk", 0),
                                "Yabancı / Karışım": res.breakdown.get("Yabancı / Karışım", 0),
                                "Saflık (%)": round(res.purity_pct, 2),
                                "Süre (ms)": round(res.process_time_ms, 2),
                            }
                        )
                        for d in res.detections:
                            all_detections.append(
                                {
                                    "Kare No": idx + 1,
                                    "Zaman (sn)": time_sec,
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
                            )
                    idx += 1
                    prog.progress(min(1.0, idx / total_frames))
                cap.release()

                product_slug = "yesil_mercimek" if product == "green_lentil" else "kirmizi_mercimek"
                excel_bytes = build_video_excel_bytes(
                    frame_summaries, all_detections, product=product, source_name=vid_name
                )
                saved_path = save_report_to_disk(excel_bytes, prefix=f"video_{product_slug}")
                st.session_state["last_video_excel"] = excel_bytes
                st.session_state["last_video_path"] = str(saved_path)
                st.session_state["last_video_summary"] = pd.DataFrame(frame_summaries)
                st.success(
                    f"Video analizi tamamlandı ({PRODUCT_LABELS[product]})! "
                    f"Excel raporu kaydedildi: `{saved_path}`"
                )

            if "last_video_excel" in st.session_state:
                product_slug = "yesil_mercimek" if product == "green_lentil" else "kirmizi_mercimek"
                st.download_button(
                    label="Son Video Analizini Excel Olarak İndir (.xlsx)",
                    data=st.session_state["last_video_excel"],
                    file_name=f"akyurek_video_{product_slug}.xlsx",
                    mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                )
                with st.expander("Video Kare Bazlı Özet Tablosu"):
                    st.dataframe(
                        st.session_state["last_video_summary"],
                        use_container_width=True,
                        hide_index=True,
                    )
                if play_live:
                    return

            frame_idx = st.slider("Tek Kare İnceleme", 0, max(0, total_frames - 1), 0)
            cap.set(cv2.CAP_PROP_POS_FRAMES, frame_idx)
            ok, frame = cap.read()
            cap.release()
            if ok:
                if max(frame.shape[:2]) > 800:
                    scale = 800.0 / max(frame.shape[:2])
                    frame = cv2.resize(
                        frame, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA
                    )
                input_bgr = frame

    if input_bgr is None:
        st.warning("Analiz için bir görüntü yükleyin veya 'Hazır Demo Senaryosu'nu seçin.")
        return

    # Run QC analysis
    result = analyze_image(input_bgr, cfg)
    _render_kpis(result)

    product_slug = "yesil_mercimek" if product == "green_lentil" else "kirmizi_mercimek"
    excel_bytes = build_photo_excel_bytes(result, product=product, source_name=mode)
    photo_sig = (
        mode,
        product,
        result.total_count,
        result.ok_count,
        result.defect_count,
        round(result.purity_pct, 1),
    )
    if st.session_state.get("last_photo_sig") != photo_sig:
        saved_auto = save_report_to_disk(excel_bytes, prefix=f"foto_{product_slug}")
        st.session_state["last_photo_sig"] = photo_sig
        st.session_state["last_photo_path"] = str(saved_auto)

    if "last_photo_path" in st.session_state:
        st.caption(
            f"Seçili Ürün: **{PRODUCT_LABELS[product]}** | Son Excel kaydı: `{st.session_state['last_photo_path']}`"
        )

    st.markdown("---")

    # Side-by-side comparison
    left, right = st.columns(2)
    with left:
        st.subheader("Orijinal Kamera Görüntüsü")
        st.image(cv2.cvtColor(input_bgr, cv2.COLOR_BGR2RGB), use_container_width=True)
    with right:
        st.subheader("AI Tespit & Valf Kanal Haritası")
        st.image(cv2.cvtColor(result.annotated_bgr, cv2.COLOR_BGR2RGB), use_container_width=True)

    # Legend
    st.caption(
        "Renk Kodları: Yeşil = Sağlam (OK) | Kırmızı = Kırık / Ezilmiş | "
        "Turuncu = Lekeli / Renk Bozuk | Mor = Yabancı Madde / Karışım"
    )

    st.markdown("---")

    # Breakdown chart + Reject Log
    df = result.to_dataframe()
    c_chart, c_log = st.columns([1, 2])

    with c_chart:
        st.subheader("Sınıf Dağılımı")
        bd_df = pd.DataFrame(
            {"Sınıf": list(result.breakdown.keys()), "Adet": list(result.breakdown.values())}
        ).set_index("Sınıf")
        st.bar_chart(bd_df)

    with c_log:
        st.subheader("Sanal Hava Valfi (PLC Reject) Logu")
        reject_df = df[df["Karar"] == "REJECT"] if not df.empty else df
        if reject_df.empty:
            st.success("Bu karede kusurlu tane veya yabancı madde tespit edilmedi.")
        else:
            st.dataframe(
                reject_df[
                    ["Tane ID", "Durum", "Valf Kanalı", "Üfleme (ms)", "Güven (%)", "Açıklama"]
                ],
                use_container_width=True,
                hide_index=True,
            )

    # Full report + Excel / CSV download
    with st.expander("Tüm Tane Analiz Tablosu ve Vardiya Raporu"):
        st.dataframe(df, use_container_width=True, hide_index=True)
        c_dl1, c_dl2, c_dl3 = st.columns(3)
        with c_dl1:
            st.download_button(
                label="Excel Raporu İndir (.xlsx)",
                data=excel_bytes,
                file_name=f"akyurek_foto_{product_slug}.xlsx",
                mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )
        with c_dl2:
            csv_bytes = df.to_csv(index=False).encode("utf-8-sig")
            st.download_button(
                label="CSV Raporu İndir (.csv)",
                data=csv_bytes,
                file_name=f"akyurek_foto_{product_slug}.csv",
                mime="text/csv",
            )
        with c_dl3:
            if st.button("Raporu Klasöre Kaydet (reports/)"):
                saved_p = save_report_to_disk(excel_bytes, prefix=f"foto_{product_slug}")
                st.success(f"Kaydedildi: `{saved_p}`")


if __name__ == "__main__":
    main()
