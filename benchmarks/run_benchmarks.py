# FILE: benchmarks/run_benchmarks.py
"""
Quantitative Computer Vision Benchmark & Ablation Suite — Dolmen Clothes CMS (FYP_CMS_V.2.0).

Measures and exports reproducible academic metrics + Matplotlib charts to `benchmarks/results/`:
1. Apparel Attribute Tagging  -> Accuracy, Latency (ms/img)
2. CBIR Visual Search Ablation -> OpenCLIP ViT-B-32 vs ResNet50 vs Spatial Descriptor
                                  (Top-1, Top-5 Recall@5, MRR@5, Query Latency ms)
3. Counter Detection Ablation -> YOLOv8n PyTorch (.pt) vs YOLOv8n ONNX (.onnx)
                                  (Avg/P95 Latency ms, CPU FPS) + Fabric Defect QA F1

Usage:
    python benchmarks/run_benchmarks.py
"""
import datetime
import json
import os
import platform
import random
import statistics
import sys
import tempfile
import time
from PIL import Image, ImageDraw, ImageEnhance

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from config import MODEL_DIR
from database import DBManager
from vision.tagger import ApparelTagger, CLOTHING_COLORS
from vision.cbir import VisualSearchEngine
from vision.detector import GarmentDetector


def _make_garment_image(rgb, shape="shirt", size=(256, 256), defect=None, seed=0):
    """Generates a clean synthetic garment image on a studio counter background."""
    rng = random.Random(seed)
    img = Image.new("RGB", size, (238, 240, 244))
    draw = ImageDraw.Draw(img)
    w, h = size
    if shape == "dress":
        box = (int(w * 0.28), int(h * 0.12), int(w * 0.72), int(h * 0.90))
    elif shape == "jeans":
        box = (int(w * 0.30), int(h * 0.14), int(w * 0.70), int(h * 0.88))
    else:
        box = (int(w * 0.18), int(h * 0.18), int(w * 0.82), int(h * 0.82))
    draw.rectangle(box, fill=rgb)

    x1, y1, x2, y2 = box
    for y in range(y1 + 6, y2 - 6, 12):
        shade = tuple(max(0, min(255, c + rng.randint(-8, 8))) for c in rgb)
        draw.line([(x1 + 4, y), (x2 - 4, y)], fill=shade, width=1)

    if defect == "stain":
        sx, sy = (x1 + x2) // 2 + 12, (y1 + y2) // 2 + 8
        stain_col = (255 - rgb[0], max(0, 255 - rgb[1] - 40), max(0, 255 - rgb[2] - 80))
        draw.ellipse((sx - 18, sy - 16, sx + 18, sy + 16), fill=stain_col)
    elif defect == "tear":
        tx, ty = (x1 + x2) // 2 - 10, (y1 + y2) // 2 - 6
        draw.rectangle((tx - 16, ty - 16, tx + 16, ty + 16), fill=(250, 250, 250))
        draw.line([(tx - 16, ty - 16), (tx + 16, ty + 16)], fill=(15, 15, 15), width=4)
        draw.line([(tx - 16, ty + 16), (tx + 16, ty - 16)], fill=(15, 15, 15), width=4)
    return img


def _perturb_query(img, seed=0):
    """Simulates real-world POS webcam query variation (brightness/contrast/crop)."""
    rng = random.Random(seed)
    w, h = img.size
    m = rng.randint(4, 14)
    cropped = img.crop((m, m, w - m, h - m)).resize((w, h), Image.BILINEAR)
    cropped = ImageEnhance.Brightness(cropped).enhance(rng.uniform(0.88, 1.12))
    cropped = ImageEnhance.Contrast(cropped).enhance(rng.uniform(0.90, 1.10))
    return cropped


def benchmark_tagging():
    tagger = ApparelTagger()
    palette_samples = [
        ("Black", CLOTHING_COLORS["Black"], "shirt"),
        ("White", CLOTHING_COLORS["White"], "shirt"),
        ("Navy", CLOTHING_COLORS["Navy"], "shirt"),
        ("Red", CLOTHING_COLORS["Red"], "shirt"),
        ("Maroon", CLOTHING_COLORS["Maroon"], "dress"),
        ("Pink", CLOTHING_COLORS["Pink"], "dress"),
        ("Green", CLOTHING_COLORS["Green"], "shirt"),
        ("Olive", CLOTHING_COLORS["Olive"], "shirt"),
        ("Yellow", CLOTHING_COLORS["Yellow"], "shirt"),
        ("Beige", CLOTHING_COLORS["Beige"], "shirt"),
        ("Denim Blue", CLOTHING_COLORS["Denim Blue"], "jeans"),
        ("Purple", CLOTHING_COLORS["Purple"], "dress"),
    ]
    color_correct = 0
    latencies = []
    for idx, (cname, rgb, shape) in enumerate(palette_samples):
        img = _make_garment_image(rgb, shape=shape, seed=idx)
        pred = tagger.predict(img)
        latencies.append(pred["latency_ms"])
        if pred["color"] == cname:
            color_correct += 1

    n = len(palette_samples)
    return {
        "backend": tagger.backend_name,
        "samples": n,
        "color_accuracy": round(color_correct / float(n), 4),
        "avg_latency_ms": round(statistics.mean(latencies), 2),
        "p95_latency_ms": round(sorted(latencies)[int(0.95 * (n - 1))], 2),
    }


def _eval_single_cbir_backend(backend_name):
    tmp_dir = tempfile.mkdtemp(prefix="cms_bench_")
    db_path = os.path.join(tmp_dir, "bench.db")
    db = DBManager(db_path)
    cbir = VisualSearchEngine(db, preferred_backend=backend_name)
    if cbir.backend_name != backend_name:
        return None

    catalog = [
        ("Navy Winter Jacket", "Men", "Winter", "Navy", "Jacket", CLOTHING_COLORS["Navy"], "shirt"),
        ("Black Slim Jeans", "Men", "All Season", "Black", "Jeans", CLOTHING_COLORS["Black"], "jeans"),
        ("White Cotton Shirt", "Men", "Summer", "White", "Shirt", CLOTHING_COLORS["White"], "shirt"),
        ("Maroon Festive Dress", "Women", "Winter", "Maroon", "Dress", CLOTHING_COLORS["Maroon"], "dress"),
        ("Pink Summer Kurta", "Women", "Summer", "Pink", "Kurta", CLOTHING_COLORS["Pink"], "dress"),
        ("Olive Cargo Trousers", "Men", "All Season", "Olive", "Trousers", CLOTHING_COLORS["Olive"], "jeans"),
        ("Yellow Kids Tee", "Kids", "Summer", "Yellow", "T-Shirt", CLOTHING_COLORS["Yellow"], "shirt"),
        ("Teal Casual Hoodie", "Men", "Winter", "Teal", "Hoodie", CLOTHING_COLORS["Teal"], "shirt"),
        ("Beige Linen Kurta", "Men", "Summer", "Beige", "Kurta", CLOTHING_COLORS["Beige"], "shirt"),
        ("Purple Party Dress", "Women", "All Season", "Purple", "Dress", CLOTHING_COLORS["Purple"], "dress"),
        ("Red Sports Hoodie", "Kids", "Winter", "Red", "Hoodie", CLOTHING_COLORS["Red"], "shirt"),
        ("Denim Blue Jacket", "Women", "All Season", "Denim Blue", "Jacket", CLOTHING_COLORS["Denim Blue"], "shirt"),
    ]

    item_refs = []
    dim = 0
    for idx, (name, cat, sea, col, typ, rgb, shape) in enumerate(catalog):
        img = _make_garment_image(rgb, shape=shape, seed=idx + 10)
        p = os.path.join(tmp_dir, "item_{}.jpg".format(idx))
        img.save(p, quality=92)
        iid = db.add_item(name, cat, sea, 1000, 1500, opening_stock=10, color=col, apparel_type=typ, image_path=p)
        meta = cbir.index_item(iid, p)
        dim = meta["dim"]
        item_refs.append((iid, img))

    top1_hits, top5_hits, rr_sum = 0, 0, 0.0
    latencies = []
    queries_per_item = 3
    total_queries = len(item_refs) * queries_per_item

    for q_idx, (true_id, ref_img) in enumerate(item_refs):
        for v in range(queries_per_item):
            q_img = _perturb_query(ref_img, seed=q_idx * 100 + v)
            out = cbir.search_similar(q_img, top_k=5, in_stock_only=True)
            latencies.append(out["latency_ms"])
            ranked_ids = [r["item_id"] for r in out["results"]]
            if ranked_ids and ranked_ids[0] == true_id:
                top1_hits += 1
            if true_id in ranked_ids:
                top5_hits += 1
                rr_sum += 1.0 / (ranked_ids.index(true_id) + 1)

    return {
        "backend": cbir.backend_name,
        "dim": dim,
        "catalog_size": len(catalog),
        "queries": total_queries,
        "top1_accuracy": round(top1_hits / float(total_queries), 4),
        "top5_recall": round(top5_hits / float(total_queries), 4),
        "mrr_at_5": round(rr_sum / float(total_queries), 4),
        "avg_latency_ms": round(statistics.mean(latencies), 2),
        "p95_latency_ms": round(sorted(latencies)[int(0.95 * (total_queries - 1))], 2),
    }


def benchmark_cbir_ablation():
    ablation = []
    for name in ("fashion-clip", "resnet50", "spatial-descriptor"):
        res = _eval_single_cbir_backend(name)
        if res is not None:
            ablation.append(res)
    return ablation


def benchmark_detector_ablation_and_qa():
    # 1. Ablate YOLOv8n PyTorch (.pt) vs YOLOv8n ONNX (.onnx) on 640x480 frames
    sample_frames = [_make_garment_image(CLOTHING_COLORS["Navy"], shape="shirt", size=(640, 480), seed=i)
                     for i in range(10)]
    det_ablation = []
    try:
        from ultralytics import YOLO

        for fname, label in (("yolov8n.pt", "yolov8n-pt"), ("yolov8n.onnx", "yolov8n-onnx")):
            path = os.path.join(MODEL_DIR, fname)
            if not os.path.exists(path):
                continue
            model = YOLO(path, task="detect") if fname.endswith(".onnx") else YOLO(path)
            # Warmup 1 frame
            model.predict(sample_frames[0], conf=0.45, verbose=False)
            lats = []
            for frame in sample_frames:
                t0 = time.perf_counter()
                model.predict(frame, conf=0.45, verbose=False)
                lats.append((time.perf_counter() - t0) * 1000.0)
            avg_ms = statistics.mean(lats)
            det_ablation.append({
                "backend": label,
                "avg_latency_ms": round(avg_ms, 2),
                "p95_latency_ms": round(sorted(lats)[int(0.95 * (len(lats) - 1))], 2),
                "cpu_fps": round(1000.0 / max(1e-3, avg_ms), 2),
            })
    except Exception:
        pass

    # Always include active GarmentDetector pipeline result
    detector = GarmentDetector()
    det_latencies = [detector.detect_garments(f)["latency_ms"] for f in sample_frames]
    avg_det_ms = statistics.mean(det_latencies)

    # 2. Fabric defect QA Precision / Recall / F1
    tp = fp = fn = tn = 0
    qa_latencies = []
    colors = [CLOTHING_COLORS["Navy"], CLOTHING_COLORS["Beige"], CLOTHING_COLORS["Olive"],
              CLOTHING_COLORS["Red"], CLOTHING_COLORS["Teal"], CLOTHING_COLORS["Pink"]]
    for idx, rgb in enumerate(colors):
        clean_img = _make_garment_image(rgb, shape="shirt", seed=idx)
        r_clean = detector.inspect_defects(clean_img)
        qa_latencies.append(r_clean["latency_ms"])
        if r_clean["status"] == "PASS":
            tn += 1
        else:
            fp += 1

        def_kind = "stain" if idx % 2 == 0 else "tear"
        bad_img = _make_garment_image(rgb, shape="shirt", defect=def_kind, seed=idx + 50)
        r_bad = detector.inspect_defects(bad_img)
        qa_latencies.append(r_bad["latency_ms"])
        if r_bad["status"] == "FLAGGED":
            tp += 1
        else:
            fn += 1

    precision = tp / float(tp + fp) if (tp + fp) else 0.0
    recall = tp / float(tp + fn) if (tp + fn) else 0.0
    f1 = (2 * precision * recall / (precision + recall)) if (precision + recall) else 0.0

    return {
        "counter_backend": detector.counter_backend,
        "counter_avg_latency_ms": round(avg_det_ms, 2),
        "counter_p95_latency_ms": round(sorted(det_latencies)[int(0.95 * (len(det_latencies) - 1))], 2),
        "counter_cpu_fps": round(1000.0 / max(1e-3, avg_det_ms), 2),
        "detector_ablation": det_ablation,
        "defect_backend": detector.defect_backend,
        "defect_precision": round(precision, 4),
        "defect_recall": round(recall, 4),
        "defect_f1": round(f1, 4),
        "defect_avg_latency_ms": round(statistics.mean(qa_latencies), 2),
    }


def generate_charts(results, res_dir):
    """Generates high-DPI Matplotlib ablation charts for GitHub README & reports."""
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except ImportError:
        return []

    generated = []

    # Chart 1: CBIR Ablation (OpenCLIP vs ResNet50 vs Spatial Descriptor)
    cbir_list = results.get("cbir_ablation") or []
    if cbir_list:
        names = [r["backend"] for r in cbir_list]
        top1 = [r["top1_accuracy"] * 100.0 for r in cbir_list]
        top5 = [r["top5_recall"] * 100.0 for r in cbir_list]
        lats = [r["avg_latency_ms"] for r in cbir_list]

        fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(10.5, 4.2), dpi=150)
        x = list(range(len(names)))
        w = 0.34
        b1 = ax1.bar([i - w / 2 for i in x], top1, width=w, label="Top-1 Accuracy", color="#0f766e")
        b2 = ax1.bar([i + w / 2 for i in x], top5, width=w, label="Top-5 Recall", color="#7c3aed")
        ax1.set_xticks(x)
        ax1.set_xticklabels(names, fontsize=9)
        ax1.set_ylim(0, 115)
        ax1.set_ylabel("Score (%)")
        ax1.set_title("CBIR Visual Search Accuracy (36 Queries)")
        ax1.legend(loc="lower right", fontsize=8)
        ax1.grid(axis="y", linestyle="--", alpha=0.35)
        for bars in (b1, b2):
            for bar in bars:
                ax1.text(bar.get_x() + bar.get_width() / 2, bar.get_height() + 1.5,
                         "{:.1f}%".format(bar.get_height()), ha="center", va="bottom", fontsize=8)

        b3 = ax2.bar(x, lats, width=0.45, color=["#0d9488", "#2563eb", "#64748b"][:len(names)])
        ax2.set_xticks(x)
        ax2.set_xticklabels(names, fontsize=9)
        ax2.set_ylabel("Avg Query Latency (ms)")
        ax2.set_title("CBIR CPU Inference Latency")
        ax2.grid(axis="y", linestyle="--", alpha=0.35)
        for bar in b3:
            ax2.text(bar.get_x() + bar.get_width() / 2, bar.get_height() + max(lats) * 0.02,
                     "{:.1f} ms".format(bar.get_height()), ha="center", va="bottom", fontsize=8)

        plt.tight_layout()
        p1 = os.path.join(res_dir, "cbir_ablation.png")
        plt.savefig(p1)
        plt.close(fig)
        generated.append("cbir_ablation.png")

    # Chart 2: YOLOv8n PyTorch vs ONNX CPU Latency & FPS
    det_list = results.get("detector_qa", {}).get("detector_ablation") or []
    if det_list:
        names = [r["backend"] for r in det_list]
        lats = [r["avg_latency_ms"] for r in det_list]
        fps_vals = [r["cpu_fps"] for r in det_list]

        fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(9.5, 4.0), dpi=150)
        x = list(range(len(names)))
        c_bars = ["#d97706", "#059669"][:len(names)]

        b1 = ax1.bar(x, lats, width=0.42, color=c_bars)
        ax1.set_xticks(x)
        ax1.set_xticklabels(names, fontsize=9)
        ax1.set_ylabel("Avg Frame Latency (ms) — Lower is Better")
        ax1.set_title("YOLOv8n CPU Latency (640x480)")
        ax1.grid(axis="y", linestyle="--", alpha=0.35)
        for bar in b1:
            ax1.text(bar.get_x() + bar.get_width() / 2, bar.get_height() + max(lats) * 0.02,
                     "{:.1f} ms".format(bar.get_height()), ha="center", va="bottom", fontsize=9)

        b2 = ax2.bar(x, fps_vals, width=0.42, color=c_bars)
        ax2.set_xticks(x)
        ax2.set_xticklabels(names, fontsize=9)
        ax2.set_ylabel("Throughput (FPS) — Higher is Better")
        ax2.set_title("YOLOv8n CPU Throughput (FPS)")
        ax2.grid(axis="y", linestyle="--", alpha=0.35)
        for bar in b2:
            ax2.text(bar.get_x() + bar.get_width() / 2, bar.get_height() + max(fps_vals) * 0.02,
                     "{:.2f} FPS".format(bar.get_height()), ha="center", va="bottom", fontsize=9)

        plt.tight_layout()
        p2 = os.path.join(res_dir, "detector_ablation.png")
        plt.savefig(p2)
        plt.close(fig)
        generated.append("detector_ablation.png")

    return generated


def write_markdown_report(results, out_path):
    t = results["tagging"]
    c_ab = results["cbir_ablation"]
    c_main = c_ab[0]
    d = results["detector_qa"]

    md = [
        "# Computer Vision Quantitative Benchmarks & Ablation Study — Dolmen Clothes CMS",
        "",
        "- **Generated:** `{}`".format(results["timestamp"]),
        "- **Platform:** `{}` | **Python:** `{}`".format(results["platform"], results["python"]),
        "",
        "## 1. End-to-End Summary (Active Offline CPU Pipeline)",
        "",
        "| Module | Active Backend | Key Accuracy Metric | Avg Latency (ms) | Throughput / Notes |",
        "| :--- | :--- | :--- | :---: | :--- |",
        "| **Apparel Auto-Tagging** | `{}` | Color Acc: **{:.1f}%** ({} samples) | `{}` ms | P95: `{}` ms |".format(
            t["backend"], t["color_accuracy"] * 100, t["samples"], t["avg_latency_ms"], t["p95_latency_ms"]),
        "| **Visual Search (CBIR)** | `{}` | Top-1: **{:.1f}%** / Top-5: **{:.1f}%** / MRR@5: **{:.3f}** | `{}` ms | {} catalog, {} queries |".format(
            c_main["backend"], c_main["top1_accuracy"] * 100, c_main["top5_recall"] * 100, c_main["mrr_at_5"],
            c_main["avg_latency_ms"], c_main["catalog_size"], c_main["queries"]),
        "| **Counter Garment Detection** | `{}` | 640x480 live frame localization | `{}` ms | **{:.2f} FPS** (P95: {} ms) |".format(
            d["counter_backend"], d["counter_avg_latency_ms"], d["counter_cpu_fps"], d["counter_p95_latency_ms"]),
        "| **Fabric Defect QA** | `{}` | Precision: **{:.1f}%** / Recall: **{:.1f}%** / F1: **{:.1f}%** | `{}` ms | Stain & tear QA check |".format(
            d["defect_backend"], d["defect_precision"] * 100, d["defect_recall"] * 100,
            d["defect_f1"] * 100, d["defect_avg_latency_ms"]),
        "",
        "## 2. CBIR Visual Search Ablation (OpenCLIP vs. ResNet50 vs. Spatial Descriptor)",
        "",
        "| Embedding Model | Dim | Top-1 Acc | Top-5 Recall | MRR@5 | Avg Latency | P95 Latency |",
        "| :--- | :---: | :---: | :---: | :---: | :---: | :---: |",
    ]
    for r in c_ab:
        md.append("| `{}` | {} | **{:.1f}%** | **{:.1f}%** | `{:.3f}` | `{} ms` | `{} ms` |".format(
            r["backend"], r["dim"], r["top1_accuracy"] * 100, r["top5_recall"] * 100,
            r["mrr_at_5"], r["avg_latency_ms"], r["p95_latency_ms"]))

    if "cbir_ablation.png" in results.get("charts", []):
        md += ["", "![CBIR Ablation Chart](./cbir_ablation.png)"]

    if d.get("detector_ablation"):
        md += [
            "",
            "## 3. YOLOv8n Runtime Ablation (PyTorch CPU vs. ONNX Runtime CPU)",
            "",
            "| Runtime Backend | Avg Latency (640x480) | P95 Latency | CPU Throughput |",
            "| :--- | :---: | :---: | :---: |",
        ]
        for r in d["detector_ablation"]:
            md.append("| `{}` | `{} ms` | `{} ms` | **{:.2f} FPS** |".format(
                r["backend"], r["avg_latency_ms"], r["p95_latency_ms"], r["cpu_fps"]))
        if "detector_ablation.png" in results.get("charts", []):
            md += ["", "![Detector Ablation Chart](./detector_ablation.png)"]

    md += [
        "",
        "> **Reproduce:** `python benchmarks/run_benchmarks.py`",
        "",
    ]
    with open(out_path, "w", encoding="utf-8") as f:
        f.write("\n".join(md))


def main():
    res_dir = os.path.join(ROOT, "benchmarks", "results")
    os.makedirs(res_dir, exist_ok=True)
    cbir_ab = benchmark_cbir_ablation()
    results = {
        "timestamp": datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "platform": platform.platform(),
        "python": platform.python_version(),
        "tagging": benchmark_tagging(),
        "cbir": cbir_ab[0],
        "cbir_ablation": cbir_ab,
        "detector_qa": benchmark_detector_ablation_and_qa(),
    }
    results["charts"] = generate_charts(results, res_dir)
    json_path = os.path.join(res_dir, "benchmark_results.json")
    md_path = os.path.join(res_dir, "BENCHMARKS.md")
    with open(json_path, "w", encoding="utf-8") as f:
        json.dump(results, f, indent=2)
    write_markdown_report(results, md_path)
    print("Benchmarks & charts complete!")
    print("  JSON     ->", json_path)
    print("  Markdown ->", md_path)
    print("  Charts   ->", results["charts"])
    print(open(md_path, "r", encoding="utf-8").read())


if __name__ == "__main__":
    main()
