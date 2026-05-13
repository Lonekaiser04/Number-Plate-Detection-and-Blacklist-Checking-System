"""
web_app/app.py
--------------
Flask application — now uses SQLite for blacklist + detection logs.
"""

import os
import cv2
import numpy as np
import pytesseract
from flask import Flask, render_template, request, jsonify, send_from_directory
from werkzeug.utils import secure_filename
import base64
import time
import logging
from pathlib import Path

# Set Tesseract path for Linux
if not os.path.exists(r'C:\Program Files\Tesseract-OCR\tesseract.exe'):
    pytesseract.pytesseract.tesseract_cmd = '/usr/bin/tesseract'

import sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from core.detector import PlateDetector
from core.ocr_engine import OCREngine
from core.blacklist import BlacklistManager
from core.database import init_db, log_detection, logs_get_stats

app = Flask(__name__)
app.config['UPLOAD_FOLDER'] = '/tmp/uploads'
app.config['MAX_CONTENT_LENGTH'] = 16 * 1024 * 1024

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

Path(app.config['UPLOAD_FOLDER']).mkdir(parents=True, exist_ok=True)

# Initialize DB and components
init_db()

try:
    detector  = PlateDetector();  logger.info("✅ Detector ready")
except Exception as e:
    logger.error(f"❌ Detector: {e}"); detector = None

try:
    ocr = OCREngine(); logger.info("✅ OCR ready")
except Exception as e:
    logger.error(f"❌ OCR: {e}"); ocr = None

try:
    blacklist = BlacklistManager(); logger.info(f"✅ Blacklist ready ({len(blacklist.df)} entries)")
except Exception as e:
    logger.error(f"❌ Blacklist: {e}"); blacklist = None


@app.route('/')
def index():
    stats = logs_get_stats()
    return render_template('index.html', version="2.0.0",
                           blacklist_count=stats.get("blacklist_size", 0))


@app.route('/api/health')
def health_check():
    return jsonify({
        'status': 'healthy', 'timestamp': time.time(),
        'components': {
            'detector': detector is not None,
            'ocr': ocr is not None,
            'blacklist': blacklist is not None,
        }
    })


@app.route('/api/detect', methods=['POST'])
def detect_plates():
    start_time = time.time()
    try:
        if 'image' not in request.files:
            return jsonify({'error': 'No image provided'}), 400
        file = request.files['image']
        if file.filename == '':
            return jsonify({'error': 'No image selected'}), 400

        allowed = {'jpg', 'jpeg', 'png', 'bmp', 'tiff', 'webp'}
        if '.' not in file.filename or file.filename.rsplit('.', 1)[1].lower() not in allowed:
            return jsonify({'error': 'Invalid file type'}), 400

        filename = secure_filename(f"{int(time.time())}_{file.filename}")
        filepath = os.path.join(app.config['UPLOAD_FOLDER'], filename)
        file.save(filepath)

        if not detector:
            return jsonify({'error': 'Detector not initialised'}), 500

        plate_images = detector.detect_plates(filepath)

        if not plate_images:
            log_detection(
                plate_text="NO_PLATE", status="unreadable",
                reason="No plates detected in image",
                image_filename=file.filename,
                processing_time=round(time.time() - start_time, 2),
            )
            if os.path.exists(filepath):
                os.remove(filepath)
            return jsonify({
                'success': True, 'plates': [],
                'message': 'No plates detected',
                'processing_time': round(time.time() - start_time, 2),
            })

        results = []
        for i, plate_img in enumerate(plate_images):
            try:
                text = ocr.extract_text(plate_img) if ocr else "ERROR"
                is_blacklisted, reason = blacklist.check(text) if blacklist else (False, "")

                if text in ('UNREADABLE', 'ERROR'):
                    status = 'unreadable'
                    reason = reason or 'Could not extract text clearly'
                elif is_blacklisted:
                    status = 'blacklisted'
                else:
                    status = 'clean'
                    reason = 'Vehicle is not in blacklist'

                # Save to DB
                log_detection(
                    plate_text=text,
                    status=status,
                    reason=reason,
                    is_blacklisted=is_blacklisted,
                    image_filename=file.filename,
                    processing_time=round(time.time() - start_time, 2),
                )

                _, buffer = cv2.imencode('.jpg', plate_img, [cv2.IMWRITE_JPEG_QUALITY, 85])
                plate_b64 = base64.b64encode(buffer).decode('utf-8')

                results.append({
                    'index': i + 1,
                    'plate_text': text,
                    'status': status,
                    'reason': reason,
                    'is_blacklisted': is_blacklisted,
                    'plate_image': f'data:image/jpeg;base64,{plate_b64}',
                    'plate_size': {'width': plate_img.shape[1], 'height': plate_img.shape[0]},
                })
            except Exception as e:
                logger.error(f"Plate {i} error: {e}")
                results.append({'index': i+1, 'plate_text': 'ERROR',
                                'status': 'error', 'reason': str(e),
                                'is_blacklisted': False, 'plate_image': None})

        if os.path.exists(filepath):
            os.remove(filepath)

        processing_time = round(time.time() - start_time, 2)
        return jsonify({
            'success': True, 'plates': results,
            'count': len(results), 'processing_time': processing_time,
        })

    except Exception as e:
        logger.error(f"Detection error: {e}")
        return jsonify({'error': str(e),
                        'processing_time': round(time.time() - start_time, 2)}), 500


@app.errorhandler(413)
def too_large(e):
    return jsonify({'error': 'File too large (max 16MB)'}), 413

@app.errorhandler(404)
def not_found(e):
    return jsonify({'error': 'Not found'}), 404

app.start_time = time.time()
