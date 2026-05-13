from ultralytics import YOLO

# Load trained model
model = YOLO('models/50w_best.pt')

# Export to TensorFlow Lite
model.export(format='tflite', imgsz=320)

print("Model converted to TFLite")
print("File: models/50w_best_float32.tflite")
