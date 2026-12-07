# Computer Vision Quantitative Benchmarks — Dolmen Clothes CMS

- **Generated:** `2026-12-07 09:00:54`
- **Platform:** `Windows-10-10.0.19045-SP0` | **Python:** `3.8.10`

## Summary Metrics (CPU Offline Inference)

| Module | Active Backend | Key Accuracy Metric | Avg Latency (ms) | Throughput / Notes |
| :--- | :--- | :--- | :---: | :--- |
| **1. Apparel Auto-Tagging** | `offline-heuristic` | Color Acc: **100.0%** (12 samples) | `2.14` ms | P95: `1.63` ms |
| **2. Visual Search (CBIR)** | `spatial-descriptor` | Top-1: **58.3%** / Top-5: **100.0%** / MRR@5: **0.753** | `11.61` ms | 12 catalog, 36 queries |
| **3a. Counter Garment Detection** | `foreground-fallback` | 640x480 live frame localization | `7.09` ms | **141.0 FPS** (P95: 8.83 ms) |
| **3b. Fabric Defect QA** | `anomaly-patch-fallback` | Precision: **100.0%** / Recall: **100.0%** / F1: **100.0%** | `15.75` ms | Stain & tear QA check |

> **Reproduce:** `python benchmarks/run_benchmarks.py`
> Install `requirements.txt` and run `python -m vision.setup_models` to benchmark `fashion-clip`, `resnet50`, and `yolov8n-onnx` on the same pipeline.
