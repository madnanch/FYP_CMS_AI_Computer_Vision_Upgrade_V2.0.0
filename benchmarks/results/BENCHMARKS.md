# Computer Vision Quantitative Benchmarks & Ablation Study — Dolmen Clothes CMS

- **Generated:** `2026-12-07 15:02:02`
- **Platform:** `Windows-10-10.0.19045-SP0` | **Python:** `3.8.10`

## 1. End-to-End Summary (Active Offline CPU Pipeline)

| Module | Active Backend | Key Accuracy Metric | Avg Latency (ms) | Throughput / Notes |
| :--- | :--- | :--- | :---: | :--- |
| **Apparel Auto-Tagging** | `fashion-clip` | Color Acc: **100.0%** (12 samples) | `417.12` ms | P95: `453.3` ms |
| **Visual Search (CBIR)** | `fashion-clip` | Top-1: **100.0%** / Top-5: **100.0%** / MRR@5: **1.000** | `519.59` ms | 12 catalog, 36 queries |
| **Counter Garment Detection** | `yolov8n-onnx` | 640x480 live frame localization | `401.08` ms | **2.49 FPS** (P95: 408.19 ms) |
| **Fabric Defect QA** | `anomaly-patch-fallback` | Precision: **100.0%** / Recall: **100.0%** / F1: **100.0%** | `22.07` ms | Stain & tear QA check |

## 2. CBIR Visual Search Ablation (OpenCLIP vs. ResNet50 vs. Spatial Descriptor)

| Embedding Model | Dim | Top-1 Acc | Top-5 Recall | MRR@5 | Avg Latency | P95 Latency |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| `fashion-clip` | 512 | **100.0%** | **100.0%** | `1.000` | `519.59 ms` | `741.01 ms` |
| `resnet50` | 2048 | **27.8%** | **80.6%** | `0.464` | `285.49 ms` | `381.39 ms` |
| `spatial-descriptor` | 144 | **58.3%** | **100.0%** | `0.753` | `6.84 ms` | `7.79 ms` |

![CBIR Ablation Chart](./cbir_ablation.png)

## 3. YOLOv8n Runtime Ablation (PyTorch CPU vs. ONNX Runtime CPU)

| Runtime Backend | Avg Latency (640x480) | P95 Latency | CPU Throughput |
| :--- | :---: | :---: | :---: |
| `yolov8n-pt` | `322.71 ms` | `346.19 ms` | **3.10 FPS** |
| `yolov8n-onnx` | `307.17 ms` | `323.67 ms` | **3.26 FPS** |

![Detector Ablation Chart](./detector_ablation.png)

> **Reproduce:** `python benchmarks/run_benchmarks.py`
