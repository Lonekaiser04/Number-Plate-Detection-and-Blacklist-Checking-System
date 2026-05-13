# 🚗 License Plate Recognition & Blacklist Check System

A B.Tech Minor Project using Python, YOLOv8, Tesseract OCR, EasyOCR, and SQLite.  
Detects Indian vehicle license plates, reads plate numbers via dual OCR, and cross-checks against a blacklist database with full detection logging.

---

## ✨ Features

- **YOLOv8 plate detection** — custom model trained on Indian plates + contour fallback
- **Dual OCR** — Tesseract (4 PSM modes) + EasyOCR; position-aware error correction (O→0, I→1)
- **Smart preprocessing** — CLAHE → Sharpen → Bilateral → Threshold → Morphology; auto dark-plate inversion
- **Indian plate validation** — regex pattern `AA##AA####`
- **Exact + fuzzy blacklist matching** — 85% similarity threshold
- **SQLite database** — blacklist + full detection logs with timestamps
- **Streamlit dashboard** — 4-page UI: Scan, Logs, Blacklist Management, Analytics

---

## 📁 Project Structure

```
LICENSE_PD/
├── main.py                  # Desktop app entry point
├── config/settings.py       # All tunable parameters
├── core/
│   ├── detector.py          # YOLO detection + contour fallback
│   ├── preprocessor.py      # Image preprocessing pipeline
│   ├── ocr_engine.py        # OCR, correction, format validation
│   ├── blacklist.py         # Blacklist wrapper (SQLite-backed)
│   └── database.py          # SQLite CRUD + detection logs
├── streamlit_app/app.py     # Main web UI
├── web_app/app.py           # Flask API (legacy)
├── ui/                      # Legacy Tkinter desktop UI
├── models/50w_best.pt       # Trained YOLOv8 weights
├── data/license_pd.db       # SQLite database (auto-created)
└── import_csv_to_db.py      # One-time CSV → SQLite migration
```

---

## 💻 System Requirements

| Component | Minimum |
|-----------|---------|
| OS | Windows 10 / Ubuntu 20.04+ |
| Python | 3.9+ |
| RAM | 4 GB (8 GB recommended) |
| Tesseract OCR | Version 5.x |
| Disk Space | ~3 GB |

---

## ⚙️ Installation

**1. Install Tesseract OCR**

- **Windows:** Download from [UB-Mannheim](https://github.com/UB-Mannheim/tesseract/wiki), install to default path.
- **Linux:** `sudo apt update && sudo apt install tesseract-ocr`

**2. Clone & set up**

```bash
git clone <https://github.com/Lonekaiser04/Number-Plate-Detection-and-Blacklist-Checking-System>
cd LICENSE_PD
python -m venv venv && source venv/bin/activate  # or venv\Scripts\activate on Windows
pip install -r requirements.txt
```

> ⚠️ First run downloads EasyOCR models (~200 MB). Internet required.

**3. Add model weights**

Place `50w_best.pt` in `LICENSE_PD/models/`. Update `MODEL_PATH` in `config/settings.py` if using a different filename.

**4. Migrate existing blacklist (optional)**

```bash
python import_csv_to_db.py
```

The database auto-creates with 18 default entries on first run.

---

## ▶️ How to Run

**Streamlit Dashboard (recommended)**
```bash
streamlit run streamlit_app/app.py
# Opens at http://localhost:8501
```

| Page | Description |
|------|-------------|
| 🔍 Scan & Detect | Upload image, run detection, see plate + blacklist status |
| 📋 Detection Logs | Full searchable scan history |
| 🚫 Blacklist | Add, remove, search blacklisted plates |
| 📊 Analytics | Detection trends, status breakdown, alerts |

**Legacy Desktop GUI**
```bash
python main.py
```

---

## 🔍 How It Works

**Detection** → YOLOv8 (conf > 0.3, aspect ratio 1.5–6.0) → contour fallback if no detection  
**Preprocessing** → Grayscale → Upscale → CLAHE → Sharpen → Bilateral → Adaptive Threshold → Morphology → Auto-invert  
**OCR** → Tesseract (PSM 7/8/11/13) + EasyOCR + Otsu fallback → position-aware correction → format validation  
**Blacklist** → Exact match → Fuzzy match (≥85%) → Log result to SQLite

---

## ⚙️ Key Configuration (`config/settings.py`)

| Parameter | Default | Description |
|-----------|---------|-------------|
| `YOLO_CONFIDENCE` | `0.3` | Min detection confidence |
| `MIN_PLATE_ASPECT` | `1.5` | Min width:height ratio |
| `MAX_PLATE_ASPECT` | `6.0` | Max width:height ratio |
| `DARK_BG_THRESHOLD` | `0.60` | Auto-invert if >60% pixels dark |
| `FUZZY_MATCH_THRESHOLD` | `0.85` | Blacklist fuzzy similarity |
| `TESSERACT_CONF_MIN` | `60` | Min Tesseract confidence |
| `EASYOCR_CONF_MIN` | `0.6` | Min EasyOCR confidence |

---

## 🗄️ Database

Two SQLite tables in `data/license_pd.db`:

**`blacklist`** — plate number, reason, added_by, added_at, is_active  
**`detection_logs`** — timestamp, plate_text, status, reason, image_filename, processing_time, location, operator

**Via Python:**
```python
from core.database import blacklist_add, blacklist_remove, blacklist_check

blacklist_add("JK08D4356", "Seized by Police", added_by="admin")
blacklist_remove("JK08D4356")
is_bl, reason = blacklist_check("JK08D4356")
```

---

## 🧰 Tech Stack

Python 3.9+, OpenCV, YOLOv8 (Ultralytics), Tesseract / pytesseract, EasyOCR, SQLite3, Streamlit, Plotly, Pandas, Pillow

---

## 👨‍💻 Authors

**Kaiser Mohiuddin** *(Project Lead)*, **Nawazish Nabi**, **Abdul Momin**, **Auzair Yousf**  
B.Tech Computer Science Engineering — 6th Semester Minor Project

---

## 📄 License

**Proprietary — All Rights Reserved.**  
Copyright © 2025 Kaiser Mohiuddin, Nawazish Nabi, Abdul Momin, Auzair Yousf.  
For educational demonstration only. Unauthorized use or distribution is prohibited.