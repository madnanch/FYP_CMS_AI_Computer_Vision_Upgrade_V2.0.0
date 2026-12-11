# FILE: benchmarks/eval_real_fashion.py
"""
Real-Dataset Benchmark on Fashion-MNIST Clothing Subset (6 Garment Classes).

Evaluates our production vision/ modules on real clothing images (Xiao et al., 2017):
Classes mapped to Dolmen Clothes CMS APPAREL_TYPES:
  0: T-shirt/top -> T-Shirt
  1: Trouser     -> Trousers
  2: Pullover    -> Sweater
  3: Dress       -> Dress
  4: Coat        -> Jacket
  6: Shirt       -> Shirt

Outputs:
  - benchmarks/results/real_fashion_results.json
  - benchmarks/results/real_fashion_eval.png (Zero-Shot F1 & Real CBIR Top-1/Top-5 chart)

Usage:
    python benchmarks/eval_real_fashion.py
"""
import datetime
import json
import os
import statistics
import sys
import tempfile
import time
from collections import defaultdict
from PIL import Image

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from database import DBManager
from vision.cbir import VisualSearchEngine, l2_normalize, cosine_similarity

# 6 apparel classes (excluding footwear/bags)
FASHION_CLASS_MAP = {
    0: "T-Shirt",
    1: "Trousers",
    2: "Sweater",
    3: "Dress",
    4: "Jacket",
    6: "Shirt",
}

CLASS_PROMPTS = {
    "T-Shirt":  ["a photo of a t-shirt", "short sleeve casual t-shirt top"],
    "Trousers": ["a photo of trousers or pants", "long pants trousers garment"],
    "Sweater":  ["a photo of a pullover sweater", "knitted long sleeve sweater"],
    "Dress":    ["a photo of a women's dress", "one-piece dress garment"],
    "Jacket":   ["a photo of a coat or jacket", "outerwear winter coat jacket"],
    "Shirt":    ["a photo of a button-up shirt", "collared dress shirt garment"],
}


def _download_file(urls, dest_path):
    """Downloads a file with mirror fallback & resume-safe temp file."""
    import urllib.request

    if os.path.exists(dest_path) and os.path.getsize(dest_path) > 1000:
        return dest_path
    os.makedirs(os.path.dirname(dest_path), exist_ok=True)
    tmp_path = dest_path + ".part"
    last_err = None
    for url in urls:
        try:
            print("  Downloading", url)
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(req, timeout=60) as resp, open(tmp_path, "wb") as out:
                while True:
                    chunk = resp.read(65536)
                    if not chunk:
                        break
                    out.write(chunk)
            os.replace(tmp_path, dest_path)
            return dest_path
        except Exception as err:
            last_err = err
            print("  Mirror failed:", err)
    raise RuntimeError("Could not download {}: {}".format(os.path.basename(dest_path), last_err))


def load_clothing_subset(per_class=25):
    """
    Loads `per_class` real Fashion-MNIST test images per garment class as RGB PIL images.
    Downloads ONLY the 4.4 MB test split (t10k) instead of the 26 MB training split.
    """
    import gzip
    import struct

    raw_dir = os.path.join(ROOT, "benchmarks", "data", "FashionMNIST", "raw")
    img_gz = os.path.join(raw_dir, "t10k-images-idx3-ubyte.gz")
    lbl_gz = os.path.join(raw_dir, "t10k-labels-idx1-ubyte.gz")

    mirrors = [
        "https://raw.githubusercontent.com/zalandoresearch/fashion-mnist/master/data/fashion/",
        "https://github.com/zalandoresearch/fashion-mnist/raw/master/data/fashion/",
        "http://fashion-mnist.s3-website.eu-central-1.amazonaws.com/",
    ]
    _download_file([m + "t10k-images-idx3-ubyte.gz" for m in mirrors], img_gz)
    _download_file([m + "t10k-labels-idx1-ubyte.gz" for m in mirrors], lbl_gz)

    with gzip.open(lbl_gz, "rb") as f:
        _, n_lbl = struct.unpack(">II", f.read(8))
        labels = f.read(n_lbl)

    with gzip.open(img_gz, "rb") as f:
        _, n_img, rows, cols = struct.unpack(">IIII", f.read(16))
        img_bytes = f.read(n_img * rows * cols)

    buckets = defaultdict(list)
    stride = rows * cols
    for idx in range(min(n_img, n_lbl)):
        lbl = int(labels[idx])
        if lbl in FASHION_CLASS_MAP and len(buckets[lbl]) < per_class:
            raw_px = img_bytes[idx * stride: (idx + 1) * stride]
            pil_g = Image.frombytes("L", (cols, rows), raw_px)
            # Invert black-background Fashion-MNIST to bright retail-style background & upscale to 128x128 RGB
            rgb = pil_g.convert("RGB").resize((128, 128), Image.BICUBIC)
            buckets[lbl].append((rgb, FASHION_CLASS_MAP[lbl]))
        if len(buckets) == len(FASHION_CLASS_MAP) and all(len(v) >= per_class for v in buckets.values()):
            break

    samples = []
    for lbl in sorted(FASHION_CLASS_MAP.keys()):
        samples.extend(buckets[lbl])
    return samples


def eval_zero_shot_tagging(samples):
    """Evaluates OpenCLIP ViT-B-32 zero-shot garment type classification (Accuracy & Macro-F1)."""
    import torch
    import open_clip
    from config import MODEL_DIR

    model, _, preprocess = open_clip.create_model_and_transforms(
        "ViT-B-32", pretrained="laion2b_s34b_b79k", cache_dir=MODEL_DIR
    )
    model.eval()
    tokenizer = open_clip.get_tokenizer("ViT-B-32")

    labels = list(CLASS_PROMPTS.keys())
    with torch.no_grad():
        proto = []
        for lbl in labels:
            tok = tokenizer(CLASS_PROMPTS[lbl])
            f = model.encode_text(tok)
            f = f / f.norm(dim=-1, keepdim=True)
            m = f.mean(dim=0)
            proto.append(m / m.norm())
        txt_feats = torch.stack(proto, dim=0)

    tp = defaultdict(int)
    fp = defaultdict(int)
    fn = defaultdict(int)
    correct = 0
    latencies = []

    with torch.no_grad():
        for img, true_lbl in samples:
            t0 = time.perf_counter()
            x = preprocess(img).unsqueeze(0)
            feat = model.encode_image(x)
            feat = feat / feat.norm(dim=-1, keepdim=True)
            logits = (100.0 * feat @ txt_feats.T).softmax(dim=-1)[0]
            pred_lbl = labels[int(logits.argmax().item())]
            latencies.append((time.perf_counter() - t0) * 1000.0)
            if pred_lbl == true_lbl:
                correct += 1
                tp[true_lbl] += 1
            else:
                fp[pred_lbl] += 1
                fn[true_lbl] += 1

    per_class = {}
    f1s = []
    for lbl in labels:
        p = tp[lbl] / float(tp[lbl] + fp[lbl]) if (tp[lbl] + fp[lbl]) else 0.0
        r = tp[lbl] / float(tp[lbl] + fn[lbl]) if (tp[lbl] + fn[lbl]) else 0.0
        f1 = (2 * p * r / (p + r)) if (p + r) else 0.0
        f1s.append(f1)
        per_class[lbl] = {"precision": round(p, 4), "recall": round(r, 4), "f1": round(f1, 4)}

    return {
        "dataset": "Fashion-MNIST (6 Clothing Classes)",
        "samples": len(samples),
        "accuracy": round(correct / float(len(samples)), 4),
        "macro_f1": round(sum(f1s) / float(len(f1s)), 4),
        "avg_latency_ms": round(statistics.mean(latencies), 2),
        "per_class": per_class,
    }


def eval_real_cbir(samples):
    """
    Splits each class into Gallery (15/class = 90) and Query (10/class = 60)
    and evaluates class-consistent Top-1 Accuracy, Top-5 Recall, and MRR@5
    across OpenCLIP, ResNet50, and Spatial Descriptor.
    """
    by_cls = defaultdict(list)
    for img, lbl in samples:
        by_cls[lbl].append(img)

    gallery, queries = [], []
    for lbl, imgs in by_cls.items():
        split = int(len(imgs) * 0.6)
        for im in imgs[:split]:
            gallery.append((im, lbl))
        for im in imgs[split:]:
            queries.append((im, lbl))

    ablation = []
    for backend in ("fashion-clip", "resnet50", "spatial-descriptor"):
        tmp_dir = tempfile.mkdtemp(prefix="cms_real_cbir_")
        db = DBManager(os.path.join(tmp_dir, "cbir.db"))
        engine = VisualSearchEngine(db, preferred_backend=backend)
        if engine.backend_name != backend:
            continue

        # Extract gallery embeddings
        gal_vecs = []
        for idx, (im, lbl) in enumerate(gallery):
            vec, _ = engine.extract_embedding(im)
            gal_vecs.append((vec, lbl))

        top1 = top5 = 0
        rr_sum = 0.0
        lats = []
        for im, true_lbl in queries:
            q_vec, ext_ms = engine.extract_embedding(im)
            t0 = time.perf_counter()
            scored = [(cosine_similarity(q_vec, g_vec), g_lbl) for g_vec, g_lbl in gal_vecs]
            scored.sort(key=lambda x: x[0], reverse=True)
            top_lbls = [lbl for _, lbl in scored[:5]]
            search_ms = (time.perf_counter() - t0) * 1000.0
            lats.append(ext_ms + search_ms)
            if top_lbls[0] == true_lbl:
                top1 += 1
            if true_lbl in top_lbls:
                top5 += 1
                rr_sum += 1.0 / (top_lbls.index(true_lbl) + 1)

        n_q = float(len(queries))
        ablation.append({
            "backend": backend,
            "gallery_size": len(gallery),
            "query_size": len(queries),
            "top1_accuracy": round(top1 / n_q, 4),
            "top5_recall": round(top5 / n_q, 4),
            "mrr_at_5": round(rr_sum / n_q, 4),
            "avg_latency_ms": round(statistics.mean(lats), 2),
        })
    return ablation


def save_chart(tagging, cbir_ab, out_path):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(10.5, 4.1), dpi=150)

    # Left: Per-class Zero-Shot F1 (OpenCLIP on real Fashion-MNIST clothing)
    classes = list(tagging["per_class"].keys())
    f1_vals = [tagging["per_class"][c]["f1"] * 100.0 for c in classes]
    bars1 = ax1.bar(classes, f1_vals, color="#0f766e", width=0.55)
    ax1.set_ylim(0, 112)
    ax1.set_ylabel("F1-Score (%)")
    ax1.set_title("Zero-Shot OpenCLIP Tagging (Real Fashion-MNIST)")
    ax1.tick_params(axis="x", labelsize=8)
    ax1.grid(axis="y", linestyle="--", alpha=0.35)
    for b in bars1:
        ax1.text(b.get_x() + b.get_width() / 2, b.get_height() + 1.8,
                 "{:.1f}%".format(b.get_height()), ha="center", va="bottom", fontsize=7.5)

    # Right: Real-Image CBIR Top-1 & Top-5 Recall
    names = [r["backend"] for r in cbir_ab]
    t1 = [r["top1_accuracy"] * 100.0 for r in cbir_ab]
    t5 = [r["top5_recall"] * 100.0 for r in cbir_ab]
    x = list(range(len(names)))
    w = 0.34
    b1 = ax2.bar([i - w / 2 for i in x], t1, width=w, label="Top-1 Acc", color="#0f766e")
    b2 = ax2.bar([i + w / 2 for i in x], t5, width=w, label="Top-5 Recall", color="#7c3aed")
    ax2.set_xticks(x)
    ax2.set_xticklabels(names, fontsize=8.5)
    ax2.set_ylim(0, 115)
    ax2.set_ylabel("Retrieval Score (%)")
    ax2.set_title("Real-Image CBIR Ablation (90 Gallery / 60 Queries)")
    ax2.legend(loc="lower right", fontsize=8)
    ax2.grid(axis="y", linestyle="--", alpha=0.35)
    for bars in (b1, b2):
        for b in bars:
            ax2.text(b.get_x() + b.get_width() / 2, b.get_height() + 1.8,
                     "{:.1f}%".format(b.get_height()), ha="center", va="bottom", fontsize=7.5)

    plt.tight_layout()
    plt.savefig(out_path)
    plt.close(fig)


def load_local_folder(folder_path):
    """Loads labeled real garment photos from `<folder>/<ClassName>/*.jpg|png` offline."""
    samples = []
    valid_ext = (".jpg", ".jpeg", ".png", ".bmp", ".webp")
    for cls_name in sorted(os.listdir(folder_path)):
        cls_dir = os.path.join(folder_path, cls_name)
        if not os.path.isdir(cls_dir) or cls_name not in CLASS_PROMPTS:
            continue
        for fname in sorted(os.listdir(cls_dir)):
            if fname.lower().endswith(valid_ext):
                img = Image.open(os.path.join(cls_dir, fname)).convert("RGB")
                samples.append((img, cls_name))
    return samples


def main():
    local_dir = sys.argv[1] if len(sys.argv) > 1 else None
    if local_dir and os.path.isdir(local_dir):
        print("Loading labeled local garment folder:", local_dir)
        samples = load_local_folder(local_dir)
    else:
        print("Loading Fashion-MNIST (6 clothing classes, 25/class = 150 real images)...")
        samples = load_clothing_subset(per_class=25)
    if not samples:
        print("No samples found. Provide a folder with subfolders matching:", list(CLASS_PROMPTS.keys()))
        return
    print("Evaluating zero-shot OpenCLIP apparel tagging...")
    tagging = eval_zero_shot_tagging(samples)
    print("Evaluating real-image CBIR ablation (OpenCLIP vs ResNet50 vs Spatial)...")
    cbir_ab = eval_real_cbir(samples)

    res_dir = os.path.join(ROOT, "benchmarks", "results")
    os.makedirs(res_dir, exist_ok=True)
    chart_path = os.path.join(res_dir, "real_fashion_eval.png")
    save_chart(tagging, cbir_ab, chart_path)

    out = {
        "timestamp": datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "zero_shot_tagging": tagging,
        "real_cbir_ablation": cbir_ab,
        "chart": "real_fashion_eval.png",
    }
    json_path = os.path.join(res_dir, "real_fashion_results.json")
    with open(json_path, "w", encoding="utf-8") as f:
        json.dump(out, f, indent=2)
    print(json.dumps(out, indent=2))


if __name__ == "__main__":
    main()
