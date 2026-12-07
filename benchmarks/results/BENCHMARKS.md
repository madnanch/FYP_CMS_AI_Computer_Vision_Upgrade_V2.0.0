# Computer Vision Quantitative Benchmarks — Dolmen Clothes CMS

- **Generated:** `2026-12-07 14:48:12`
- **Platform:** `Windows-10-10.0.19045-SP0` | **Python:** `3.8.10`

## Summary Metrics (CPU Offline Inference)

| Module | Active Backend | Key Accuracy Metric | Avg Latency (ms) | Throughput / Notes |
| :--- | :--- | :--- | :---: | :--- |
| **1. Apparel Auto-Tagging** | `fashion-clip` | Color Acc: **100.0%** (12 samples) | `454.99` ms | P95: `474.24` ms |
| **2. Visual Search (CBIR)** | `fashion-clip` | Top-1: **100.0%** / Top-5: **100.0%** / MRR@5: **1.000** | `396.2` ms | 12 catalog, 36 queries |
| **3a. Counter Garment Detection** | `yolov8n-onnx` | 640x480 live frame localization | `363.89` ms | **2.7 FPS** (P95: 362.17 ms) |
| **3b. Fabric Defect QA** | `anomaly-patch-fallback` | Precision: **100.0%** / Recall: **100.0%** / F1: **100.0%** | `23.61` ms | Stain & tear QA check |

> **Reproduce:** `python benchmarks/run_benchmarks.py`
> Install `requirements.txt` and run `python -m vision.setup_models` to benchmark `fashion-clip`, `resnet50`, and `yolov8n-onnx` on the same pipeline.
