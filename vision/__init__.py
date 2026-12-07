# FILE: vision/__init__.py
"""
Offline Computer Vision package for Dolmen Clothes CMS (FYP_CMS_V.2.0).

Modules:
- setup_models.py : One-time local model download & ONNX export into models/
- camera.py       : Non-blocking threaded OpenCV webcam + Tkinter CameraDialog
- tagger.py       : Automated apparel attribute tagging (Category, Season, Color, Type)
- cbir.py         : Top-5 Content-Based Image Retrieval (CLIP / ResNet50 / Fallback)
- detector.py     : YOLOv8 counter garment detection & fabric defect inspection
- pipeline.py     : Unified thread-safe facade for Tkinter panels
"""
from vision.pipeline import VisionPipeline

__all__ = ["VisionPipeline"]
