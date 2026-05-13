FROM python:3.10-slim

# System dependencies: Tesseract OCR + OpenCV libs
RUN apt-get update && apt-get install -y \
    tesseract-ocr \
    libglib2.0-0 \
    libsm6 \
    libxrender1 \
    libxext6 \
    libgl1-mesa-glx \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# Copy and install Python dependencies first (layer caching)
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy rest of project
COPY . .

# Create data directory (SQLite DB lives here)
RUN mkdir -p /app/data

# Hugging Face Spaces requires port 7860
EXPOSE 7860

# Run Streamlit on port 7860
CMD ["streamlit", "run", "streamlit_app/app.py", \
     "--server.port=7860", \
     "--server.address=0.0.0.0", \
     "--server.headless=true", \
     "--browser.gatherUsageStats=false"]
