# FILE: vision/setup_models.py
"""
One-time offline model setup utility.

Run once while online:
    python -m vision.setup_models

Downloads and caches local weights into `models/` and exports YOLOv8n to ONNX
for fast CPU inference so Dolmen Clothes CMS runs 100% offline afterward.
"""
import os
import sys

# Ensure project root is on sys.path when invoked via `python -m vision.setup_models`
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from config import MODEL_DIR


def setup_yolo(export_onnx=True):
    os.makedirs(MODEL_DIR, exist_ok=True)
    try:
        from ultralytics import YOLO
    except ImportError:
        print("[SKIP] ultralytics not installed. Run: pip install ultralytics")
        return False

    pt_path = os.path.join(MODEL_DIR, "yolov8n.pt")
    print("[1/3] Preparing YOLOv8n weights ->", pt_path)
    model = YOLO("yolov8n.pt")
    if os.path.exists("yolov8n.pt") and not os.path.exists(pt_path):
        os.replace("yolov8n.pt", pt_path)
    if export_onnx:
        try:
            onnx_out = model.export(format="onnx", imgsz=640, simplify=False)
            target = os.path.join(MODEL_DIR, "yolov8n.onnx")
            if onnx_out and os.path.exists(str(onnx_out)) and os.path.abspath(str(onnx_out)) != os.path.abspath(target):
                os.replace(str(onnx_out), target)
            print("      Exported CPU-optimized ONNX ->", target)
        except Exception as err:
            print("      [WARN] ONNX export skipped:", err)
    return True


def setup_clip():
    os.makedirs(MODEL_DIR, exist_ok=True)
    try:
        import open_clip
    except ImportError:
        print("[SKIP] open-clip-torch not installed. Run: pip install open-clip-torch")
        return False

    print("[2/3] Caching OpenCLIP ViT-B-32 weights into", MODEL_DIR)
    open_clip.create_model_and_transforms(
        "ViT-B-32", pretrained="laion2b_s34b_b79k", cache_dir=MODEL_DIR
    )
    print("      OpenCLIP cached successfully.")
    return True


def setup_resnet50():
    os.makedirs(MODEL_DIR, exist_ok=True)
    try:
        import torch
        import torchvision.models as models
    except ImportError:
        print("[SKIP] torch/torchvision not installed. Run: pip install torch torchvision")
        return False

    os.environ["TORCH_HOME"] = MODEL_DIR
    print("[3/3] Caching ResNet50 weights into", MODEL_DIR)
    try:
        models.resnet50(weights=models.ResNet50_Weights.DEFAULT)
    except AttributeError:
        models.resnet50(pretrained=True)
    print("      ResNet50 cached successfully.")
    return True


def main():
    print("=== Dolmen Clothes CMS — Offline CV Model Setup ===")
    print("Target directory:", MODEL_DIR)
    setup_yolo(export_onnx=True)
    setup_clip()
    setup_resnet50()
    print("\nDone! You can now run the application 100% offline.")


if __name__ == "__main__":
    main()
