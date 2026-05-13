"""
streamlit_app/app.py
--------------------
Streamlit frontend for License Plate Detection System.
Pages:
  1. 🔍 Detect          — upload image, run detection
  2. 📋 Detection Logs  — searchable history of all scans
  3. 🚫 Blacklist        — manage blacklisted plates
  4. 📊 Analytics        — charts & stats
"""

import os
import sys
import time
import tempfile
import cv2
import numpy as np
from PIL import Image
import streamlit as st
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
from datetime import datetime

# ── Path setup ───────────────────────────────────────────────────────
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

# ── DB + core imports ─────────────────────────────────────────────────
from core.database import (
    init_db, log_detection, logs_get_recent, logs_get_stats,
    logs_get_hourly_counts, logs_search,
    blacklist_get_all, blacklist_add, blacklist_remove, blacklist_count,
)

# ── Page config ───────────────────────────────────────────────────────
st.set_page_config(
    page_title="License Plate Detection",
    page_icon="🚗",
    layout="wide",
    initial_sidebar_state="expanded",
)

# ── Initialize DB on first run ────────────────────────────────────────
init_db()

# ── Custom CSS ────────────────────────────────────────────────────────
st.markdown("""
<style>
    .stMetric { background: #f8f9fa; border-radius: 10px; padding: 10px; }
    .plate-box {
        font-size: 2rem; font-weight: bold; letter-spacing: 4px;
        font-family: monospace; text-align: center;
        padding: 12px 24px; border-radius: 8px; margin: 8px 0;
    }
    .plate-clean      { background: #d4edda; color: #155724; border: 2px solid #28a745; }
    .plate-blacklisted{ background: #f8d7da; color: #721c24; border: 2px solid #dc3545; }
    .plate-unreadable { background: #fff3cd; color: #856404; border: 2px solid #ffc107; }
    .status-badge {
        display: inline-block; padding: 4px 12px; border-radius: 20px;
        font-size: 0.85rem; font-weight: 600;
    }
    .badge-clean       { background: #28a745; color: white; }
    .badge-blacklisted { background: #dc3545; color: white; }
    .badge-unreadable  { background: #ffc107; color: #333; }
</style>
""", unsafe_allow_html=True)


# ── Cached model loader (loads once per session) ───────────────────────
@st.cache_resource(show_spinner="Loading AI models — please wait...")
def load_models():
    from core.detector import PlateDetector
    from core.ocr_engine import OCREngine
    detector = PlateDetector()
    ocr      = OCREngine()
    return detector, ocr


# ── Sidebar navigation ────────────────────────────────────────────────
st.sidebar.image(
    "https://img.icons8.com/fluency/96/license-plate.png", width=60
)
st.sidebar.title("License Plate System")
st.sidebar.caption("AI-powered ANPR for Indian plates")

page = st.sidebar.radio(
    "Navigate",
    ["🔍 Detect", "📋 Detection Logs", "🚫 Blacklist", "📊 Analytics"],
    label_visibility="collapsed",
)

# Quick stats in sidebar
try:
    stats = logs_get_stats()
    st.sidebar.divider()
    st.sidebar.metric("Total Scans",   stats["total"])
    st.sidebar.metric("Today's Scans", stats["today"])
    st.sidebar.metric("Blacklist Size", stats["blacklist_size"])
except Exception:
    pass

st.sidebar.divider()
st.sidebar.caption("Built with YOLOv8 + EasyOCR + Tesseract")


# ════════════════════════════════════════════════════════════════════
# PAGE 1 — DETECT
# ════════════════════════════════════════════════════════════════════
if page == "🔍 Detect":
    st.title("🔍 License Plate Detection")
    st.write("Upload a vehicle image to detect and check plates against the blacklist.")

    col_upload, col_opts = st.columns([3, 1])

    with col_opts:
        st.subheader("Options")
        location  = st.text_input("Location/Camera ID", placeholder="e.g. Gate-A, NH44")
        operator  = st.text_input("Operator", value="system")
        show_debug = st.checkbox("Show debug info", value=False)

    with col_upload:
        uploaded = st.file_uploader(
            "Choose an image",
            type=["jpg", "jpeg", "png", "bmp", "webp", "tiff"],
            label_visibility="collapsed",
        )

    if uploaded:
        # Show uploaded image
        img_pil = Image.open(uploaded)
        st.image(img_pil, caption="Uploaded image", use_column_width=True)

        if st.button("🚀 Detect Plates", type="primary", use_container_width=True):
            start = time.time()
            progress = st.progress(0, text="Initialising models...")

            try:
                detector, ocr = load_models()
                progress.progress(20, text="Models ready — saving image...")

                # Save to temp file
                suffix = os.path.splitext(uploaded.name)[1] or ".jpg"
                with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as tmp:
                    tmp.write(uploaded.getvalue())
                    tmp_path = tmp.name

                progress.progress(40, text="Detecting plates...")
                plate_images = detector.detect_plates(tmp_path)
                progress.progress(70, text="Running OCR...")

                if not plate_images:
                    st.warning("⚠️ No license plates detected in this image.")
                    log_detection(
                        plate_text="NO_PLATE",
                        status="unreadable",
                        reason="No plates detected",
                        image_filename=uploaded.name,
                        processing_time=round(time.time() - start, 2),
                        location=location or None,
                        operator=operator or "system",
                    )
                    progress.empty()
                else:
                    results = []
                    for i, plate_img in enumerate(plate_images):
                        text = ocr.extract_text(plate_img)

                        from core.database import blacklist_check
                        is_bl, reason = blacklist_check(text)

                        if text in ("UNREADABLE", "ERROR"):
                            status = "unreadable"
                            reason = reason or "Could not read plate clearly"
                        elif is_bl:
                            status = "blacklisted"
                        else:
                            status = "clean"
                            reason = "Not in blacklist"

                        proc_time = round(time.time() - start, 2)
                        log_id = log_detection(
                            plate_text=text,
                            status=status,
                            reason=reason,
                            is_blacklisted=is_bl,
                            image_filename=uploaded.name,
                            processing_time=proc_time,
                            location=location or None,
                            operator=operator or "system",
                        )

                        results.append({
                            "index": i + 1,
                            "plate_text": text,
                            "status": status,
                            "reason": reason,
                            "is_blacklisted": is_bl,
                            "plate_img": plate_img,
                            "log_id": log_id,
                        })

                    progress.progress(100, text="Done!")
                    time.sleep(0.3)
                    progress.empty()

                    proc_total = round(time.time() - start, 2)
                    st.success(f"✅ Detected {len(results)} plate(s) in {proc_total}s")

                    for r in results:
                        with st.container():
                            st.divider()
                            c1, c2 = st.columns([1, 2])

                            with c1:
                                plate_bgr = r["plate_img"]
                                plate_rgb = cv2.cvtColor(plate_bgr, cv2.COLOR_BGR2RGB)
                                st.image(plate_rgb, caption=f"Plate #{r['index']}", use_column_width=True)

                            with c2:
                                css_class = {
                                    "clean": "plate-clean",
                                    "blacklisted": "plate-blacklisted",
                                    "unreadable": "plate-unreadable",
                                }.get(r["status"], "plate-unreadable")

                                st.markdown(
                                    f'<div class="plate-box {css_class}">{r["plate_text"]}</div>',
                                    unsafe_allow_html=True,
                                )

                                status_emoji = {
                                    "clean": "✅", "blacklisted": "🚨", "unreadable": "⚠️"
                                }.get(r["status"], "❓")

                                st.write(f"{status_emoji} **Status:** {r['status'].upper()}")
                                st.write(f"📝 **Reason:** {r['reason']}")
                                if show_debug:
                                    st.caption(f"Log ID: {r['log_id']} | Processing: {proc_total}s")

                                if r["is_blacklisted"]:
                                    st.error("🚨 ALERT: This vehicle is on the blacklist!")

            except Exception as e:
                st.error(f"Detection failed: {e}")
                import traceback
                st.code(traceback.format_exc())
            finally:
                if 'tmp_path' in locals() and os.path.exists(tmp_path):
                    os.remove(tmp_path)


# ════════════════════════════════════════════════════════════════════
# PAGE 2 — DETECTION LOGS
# ════════════════════════════════════════════════════════════════════
elif page == "📋 Detection Logs":
    st.title("📋 Detection Logs")

    # Filters row
    fc1, fc2, fc3 = st.columns([2, 1, 1])
    with fc1:
        search_q = st.text_input("🔎 Search plate number", placeholder="e.g. JK08")
    with fc2:
        status_filter = st.selectbox(
            "Filter by status",
            ["All", "clean", "blacklisted", "unreadable", "error"]
        )
    with fc3:
        limit = st.selectbox("Show last", [50, 100, 200, 500], index=1)

    # Load data
    if search_q:
        rows = logs_search(search_q)
    elif status_filter != "All":
        rows = logs_get_recent(limit=limit, status_filter=status_filter)
    else:
        rows = logs_get_recent(limit=limit)

    if not rows:
        st.info("No detections recorded yet. Run a detection first!")
    else:
        df = pd.DataFrame(rows)

        # Format for display
        display_cols = ["detected_at", "plate_text", "status", "reason",
                        "image_filename", "processing_time", "location", "operator"]
        display_cols = [c for c in display_cols if c in df.columns]
        df_show = df[display_cols].copy()
        df_show.columns = ["Time", "Plate", "Status", "Reason",
                           "Image", "Proc. Time (s)", "Location", "Operator"][: len(display_cols)]

        # Color-coded status
        def color_status(val):
            colors = {
                "clean": "background-color: #d4edda; color: #155724",
                "blacklisted": "background-color: #f8d7da; color: #721c24",
                "unreadable": "background-color: #fff3cd; color: #856404",
                "error": "background-color: #e2e3e5; color: #383d41",
            }
            return colors.get(val, "")

        styled = df_show.style.applymap(color_status, subset=["Status"])
        st.dataframe(styled, use_container_width=True, hide_index=True)

        # Download button
        csv = df.to_csv(index=False)
        st.download_button(
            "⬇️ Download CSV",
            data=csv,
            file_name=f"detection_logs_{datetime.now().strftime('%Y%m%d_%H%M')}.csv",
            mime="text/csv",
        )


# ════════════════════════════════════════════════════════════════════
# PAGE 3 — BLACKLIST MANAGEMENT
# ════════════════════════════════════════════════════════════════════
elif page == "🚫 Blacklist":
    st.title("🚫 Blacklist Management")

    # Add new entry
    with st.expander("➕ Add New Entry", expanded=False):
        a1, a2, a3 = st.columns([2, 3, 1])
        with a1:
            new_plate = st.text_input("Plate Number", placeholder="e.g. JK08D4356")
        with a2:
            new_reason = st.selectbox(
                "Reason",
                [
                    "Stolen Vehicle", "Traffic Violation", "Hit & Run Suspect",
                    "Expired Insurance", "Unregistered Vehicle",
                    "Duplicate Number Plate", "Illegal Modification",
                    "Fake Registration", "Seized by Police", "Under Investigation",
                    "Unpaid Traffic Fines", "Other",
                ],
            )
        with a3:
            st.write("")
            st.write("")
            if st.button("Add", type="primary", use_container_width=True):
                if new_plate.strip():
                    ok = blacklist_add(new_plate.strip(), new_reason)
                    if ok:
                        st.success(f"✅ Added {new_plate.upper()} to blacklist.")
                        st.rerun()
                    else:
                        st.error("Failed to add entry.")
                else:
                    st.warning("Enter a plate number first.")

    # Current blacklist table
    st.subheader(f"Active Entries ({blacklist_count()})")
    entries = blacklist_get_all(active_only=True)

    if not entries:
        st.info("Blacklist is empty.")
    else:
        df_bl = pd.DataFrame(entries)
        show_cols = ["plate_number", "reason", "added_by", "added_at"]
        show_cols = [c for c in show_cols if c in df_bl.columns]
        df_show = df_bl[show_cols].copy()
        df_show.columns = ["Plate Number", "Reason", "Added By", "Added At"][: len(show_cols)]

        # Show with remove buttons
        st.dataframe(df_show, use_container_width=True, hide_index=True)

        st.divider()
        st.subheader("Remove Entry")
        r1, r2 = st.columns([3, 1])
        with r1:
            remove_plate = st.text_input("Plate to remove", placeholder="Exact plate number")
        with r2:
            st.write("")
            st.write("")
            if st.button("Remove", type="secondary", use_container_width=True):
                if remove_plate.strip():
                    ok = blacklist_remove(remove_plate.strip())
                    if ok:
                        st.success(f"✅ Removed {remove_plate.upper()} from blacklist.")
                        st.rerun()
                    else:
                        st.error("Entry not found or already removed.")
                else:
                    st.warning("Enter a plate number.")

        # Download blacklist
        csv_bl = df_bl.to_csv(index=False)
        st.download_button(
            "⬇️ Download Blacklist CSV",
            data=csv_bl,
            file_name=f"blacklist_{datetime.now().strftime('%Y%m%d')}.csv",
            mime="text/csv",
        )


# ════════════════════════════════════════════════════════════════════
# PAGE 4 — ANALYTICS
# ════════════════════════════════════════════════════════════════════
elif page == "📊 Analytics":
    st.title("📊 Analytics Dashboard")

    stats = logs_get_stats()

    # KPI row
    k1, k2, k3, k4, k5 = st.columns(5)
    k1.metric("Total Scans",    stats["total"])
    k2.metric("Today",          stats["today"])
    k3.metric("Blacklisted",    stats["blacklisted"])
    k4.metric("Clean",          stats["clean"])
    k5.metric("Unreadable",     stats["unreadable"])

    st.divider()

    col_pie, col_line = st.columns([1, 2])

    with col_pie:
        st.subheader("Status Breakdown")
        pie_data = {
            "Status": ["Clean", "Blacklisted", "Unreadable"],
            "Count":  [stats["clean"], stats["blacklisted"], stats["unreadable"]],
        }
        fig_pie = px.pie(
            pd.DataFrame(pie_data),
            names="Status",
            values="Count",
            color="Status",
            color_discrete_map={
                "Clean": "#28a745",
                "Blacklisted": "#dc3545",
                "Unreadable": "#ffc107",
            },
            hole=0.4,
        )
        fig_pie.update_layout(margin=dict(t=0, b=0, l=0, r=0), height=280)
        st.plotly_chart(fig_pie, use_container_width=True)

    with col_line:
        st.subheader("Detections Over Time (last 7 days)")
        hourly = logs_get_hourly_counts(days=7)
        if hourly:
            df_h = pd.DataFrame(hourly)
            fig_line = px.line(
                df_h, x="hour", y=["count", "blacklisted"],
                labels={"value": "Count", "hour": "Time", "variable": "Type"},
                color_discrete_map={"count": "#1a73e8", "blacklisted": "#dc3545"},
            )
            fig_line.update_layout(margin=dict(t=0, b=0), height=280)
            st.plotly_chart(fig_line, use_container_width=True)
        else:
            st.info("Not enough data yet. Run some detections first.")

    st.divider()
    st.subheader("Recent Blacklist Hits")
    blacklist_hits = logs_get_recent(limit=20, status_filter="blacklisted")
    if blacklist_hits:
        df_hits = pd.DataFrame(blacklist_hits)[
            ["detected_at", "plate_text", "reason", "location", "operator"]
        ]
        df_hits.columns = ["Time", "Plate", "Reason", "Location", "Operator"]
        st.dataframe(df_hits, use_container_width=True, hide_index=True)
    else:
        st.success("No blacklist hits recorded yet. 🎉")
