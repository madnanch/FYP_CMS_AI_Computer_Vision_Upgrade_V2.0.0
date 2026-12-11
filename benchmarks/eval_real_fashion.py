# FILE: benchmarks/eval_real_fashion.py
"""
Real-Dataset Benchmark on Fashion-MNIST Clothing Subset (6 Garment Classes, 600 Images).

Evaluates our production vision/ modules on 600 real clothing images (100/class)
from the Fashion-MNIST test split (Xiao et al., 2017) using batched CPU inference:
  0: T-shirt/top -> T-Shirt
  1: Trouser     -> Trousers
  2: Pullover    -> Sweater
  3: Dress       -> Dress
  4: Coat        -> Jacket
  6: Shirt       -> Shirt

Outputs:
  - benchmarks/results/real_fashion_results.json
  - benchmarks/results/real_fashion_eval.png         (Zero-Shot F1 & Real CBIR Ablation)
  - benchmarks/results/real_cbir_qualitative.png     (Qualitative Query -> Top-5 Retrieval Grid)

Usage:
    python benchmarks/eval_real_fashion.py [optional_local_folder]
"""
import datetime
import gzip
import json
import os
import statistics
import struct
import sys
import time
import urllib.request
from collections import defaultdict
from PIL import Image

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from config import MODEL_DIR
from vision.cbir import VisualSearchEngine, cosine_similarity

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


def load_clothing_subset(per_class=100):
    """Loads `per_class` real Fashion-MNIST test images per clothing class (600 total)."""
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
            rgb = pil_g.convert("RGB").resize((128, 128), Image.BICUBIC)
            buckets[lbl].append((rgb, FASHION_CLASS_MAP[lbl]))
        if len(buckets) == len(FASHION_CLASS_MAP) and all(len(v) >= per_class for v in buckets.values()):
            break

    samples = []
    for lbl in sorted(FASHION_CLASS_MAP.keys()):
        samples.extend(buckets[lbl])
    return samples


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


def _batched_encode_openclip(samples, batch_size=32):
    import torch
    import open_clip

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

    all_feats = []
    t0 = time.perf_counter()
    with torch.no_grad():
        for i in range(0, len(samples), batch_size):
            batch_imgs = [preprocess(im) for im, _ in samples[i: i + batch_size]]
            x = torch.stack(batch_imgs, dim=0)
            feats = model.encode_image(x)
            feats = feats / feats.norm(dim=-1, keepdim=True)
            all_feats.append(feats)
    elapsed_ms = (time.perf_counter() - t0) * 1000.0
    img_feats = torch.cat(all_feats, dim=0)
    per_img_ms = elapsed_ms / float(len(samples))
    return img_feats, txt_feats, labels, round(per_img_ms, 2)


def _batched_encode_resnet50(samples, batch_size=32):
    import torch
    import torchvision.models as models
    import torchvision.transforms as T_vis

    os.environ["TORCH_HOME"] = MODEL_DIR
    try:
        net = models.resnet50(weights=models.ResNet50_Weights.DEFAULT)
    except AttributeError:
        net = models.resnet50(pretrained=True)
    net.fc = torch.nn.Identity()
    net.eval()
    prep = T_vis.Compose([
        T_vis.Resize(256),
        T_vis.CenterCrop(224),
        T_vis.ToTensor(),
        T_vis.Normalize(mean=[0.485, 0.456, 0.406], std=[0.229, 0.224, 0.225]),
    ])

    all_feats = []
    t0 = time.perf_counter()
    with torch.no_grad():
        for i in range(0, len(samples), batch_size):
            x = torch.stack([prep(im) for im, _ in samples[i: i + batch_size]], dim=0)
            f = net(x)
            f = f / f.norm(dim=-1, keepdim=True)
            all_feats.append(f)
    elapsed_ms = (time.perf_counter() - t0) * 1000.0
    return torch.cat(all_feats, dim=0).cpu().numpy(), round(elapsed_ms / float(len(samples)), 2)


def _encode_spatial(samples):
    import numpy as np

    t0 = time.perf_counter()
    vecs = [VisualSearchEngine._extract_spatial_descriptor(im) for im, _ in samples]
    elapsed_ms = (time.perf_counter() - t0) * 1000.0
    return np.asarray(vecs, dtype=np.float32), round(elapsed_ms / float(len(samples)), 2)


def eval_zero_shot_from_feats(img_feats, txt_feats, labels, samples, per_img_ms):
    import torch

    tp, fp, fn = defaultdict(int), defaultdict(int), defaultdict(int)
    correct = 0
    with torch.no_grad():
        logits = (100.0 * img_feats @ txt_feats.T).softmax(dim=-1)
        preds = logits.argmax(dim=-1).cpu().tolist()

    for (_, true_lbl), pred_idx in zip(samples, preds):
        pred_lbl = labels[pred_idx]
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
        "avg_batch_ms_per_img": per_img_ms,
        "per_class": per_class,
    }


def eval_cbir_matrix(vecs_np, samples, backend_name, per_img_ms):
    """60% Gallery (360) / 40% Query (240) split per class; returns metrics + qualitative picks."""
    import numpy as np

    by_cls = defaultdict(list)
    for idx, (_, lbl) in enumerate(samples):
        by_cls[lbl].append(idx)

    gal_idx, qry_idx = [], []
    for lbl in sorted(by_cls.keys()):
        idxs = by_cls[lbl]
        split = int(len(idxs) * 0.6)
        gal_idx.extend(idxs[:split])
        qry_idx.extend(idxs[split:])

    gal_mat = vecs_np[gal_idx]
    qry_mat = vecs_np[qry_idx]
    gal_lbls = [samples[i][1] for i in gal_idx]
    qry_lbls = [samples[i][1] for i in qry_idx]

    t0 = time.perf_counter()
    sims = qry_mat @ gal_mat.T
    top5_indices = np.argsort(-sims, axis=1)[:, :5]
    search_ms = (time.perf_counter() - t0) * 1000.0 / float(len(qry_idx))

    top1 = top5 = 0
    rr_sum = 0.0
    qualitative = []
    picked_classes = set()
    picked_failure = False

    for q_pos, true_lbl in enumerate(qry_lbls):
        ranked_gal_pos = top5_indices[q_pos].tolist()
        ranked_lbls = [gal_lbls[g] for g in ranked_gal_pos]
        if ranked_lbls[0] == true_lbl:
            top1 += 1
        if true_lbl in ranked_lbls:
            top5 += 1
            rr_sum += 1.0 / (ranked_lbls.index(true_lbl) + 1)

        # Collect 3 diverse clean successes + 1 realistic failure for qualitative CV figure
        is_hit = (ranked_lbls[0] == true_lbl)
        if is_hit and true_lbl not in picked_classes and len(picked_classes) < 3:
            picked_classes.add(true_lbl)
            qualitative.append((qry_idx[q_pos], [gal_idx[g] for g in ranked_gal_pos], [float(sims[q_pos, g]) for g in ranked_gal_pos]))
        elif (not is_hit) and (not picked_failure) and true_lbl in ("Shirt", "Jacket"):
            picked_failure = True
            qualitative.append((qry_idx[q_pos], [gal_idx[g] for g in ranked_gal_pos], [float(sims[q_pos, g]) for g in ranked_gal_pos]))

    n_q = float(len(qry_idx))
    return {
        "backend": backend_name,
        "gallery_size": len(gal_idx),
        "query_size": len(qry_idx),
        "top1_accuracy": round(top1 / n_q, 4),
        "top5_recall": round(top5 / n_q, 4),
        "mrr_at_5": round(rr_sum / n_q, 4),
        "avg_batch_ms_per_img": round(per_img_ms + search_ms, 2),
    }, qualitative


def save_metrics_chart(tagging, cbir_ab, out_path):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(10.5, 4.1), dpi=150)

    classes = list(tagging["per_class"].keys())
    f1_vals = [tagging["per_class"][c]["f1"] * 100.0 for c in classes]
    bars1 = ax1.bar(classes, f1_vals, color="#0f766e", width=0.55)
    ax1.set_ylim(0, 112)
    ax1.set_ylabel("F1-Score (%)")
    ax1.set_title("Zero-Shot OpenCLIP Tagging (600 Real Images)")
    ax1.tick_params(axis="x", labelsize=8)
    ax1.grid(axis="y", linestyle="--", alpha=0.35)
    for b in bars1:
        ax1.text(b.get_x() + b.get_width() / 2, b.get_height() + 1.8,
                 "{:.1f}%".format(b.get_height()), ha="center", va="bottom", fontsize=7.5)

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
    ax2.set_title("Real-Image CBIR (360 Gallery / 240 Queries)")
    ax2.legend(loc="lower right", fontsize=8)
    ax2.grid(axis="y", linestyle="--", alpha=0.35)
    for bars in (b1, b2):
        for b in bars:
            ax2.text(b.get_x() + b.get_width() / 2, b.get_height() + 1.8,
                     "{:.1f}%".format(b.get_height()), ha="center", va="bottom", fontsize=7.5)

    plt.tight_layout()
    plt.savefig(out_path)
    plt.close(fig)


def save_qualitative_grid(samples, qualitative, out_path):
    """Saves a 4-row qualitative CBIR visual grid (Query -> Top-5 Ranked Matches)."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    rows = len(qualitative)
    if rows == 0:
        return
    fig, axes = plt.subplots(rows, 6, figsize=(9.2, 1.55 * rows), dpi=160)
    if rows == 1:
        axes = [axes]

    for r_i, (q_idx, top5_idxs, scores) in enumerate(qualitative):
        q_img, q_lbl = samples[q_idx]
        ax_q = axes[r_i][0]
        ax_q.imshow(q_img)
        ax_q.set_title("Query:\n{}".format(q_lbl), fontsize=7.8, fontweight="bold", color="#0f172a")
        ax_q.set_xticks([]); ax_q.set_yticks([])
        for sp in ax_q.spines.values():
            sp.set_edgecolor("#0f766e"); sp.set_linewidth(2.0)

        for rank, (g_idx, sc) in enumerate(zip(top5_idxs, scores), 1):
            g_img, g_lbl = samples[g_idx]
            ax = axes[r_i][rank]
            ax.imshow(g_img)
            ok = (g_lbl == q_lbl)
            col = "#059669" if ok else "#dc2626"
            ax.set_title("#{} {} ({:.0f}%)".format(rank, g_lbl, sc * 100.0), fontsize=7.2, color=col)
            ax.set_xticks([]); ax.set_yticks([])
            for sp in ax.spines.values():
                sp.set_edgecolor(col); sp.set_linewidth(1.8)

    plt.tight_layout(pad=0.5)
    plt.savefig(out_path)
    plt.close(fig)


def main():
    local_dir = sys.argv[1] if len(sys.argv) > 1 else None
    if local_dir and os.path.isdir(local_dir):
        print("Loading labeled local garment folder:", local_dir)
        samples = load_local_folder(local_dir)
    else:
        print("Loading Fashion-MNIST (6 clothing classes, 100/class = 600 real images)...")
        samples = load_clothing_subset(per_class=100)
    if not samples:
        print("No samples found.")
        return

    print("1/3 Batched OpenCLIP ViT-B-32 encoding (600 images)...")
    clip_feats, txt_feats, labels, clip_ms = _batched_encode_openclip(samples, batch_size=32)
    tagging = eval_zero_shot_from_feats(clip_feats, txt_feats, labels, samples, clip_ms)
    clip_cbir, qual = eval_cbir_matrix(clip_feats.cpu().numpy(), samples, "fashion-clip", clip_ms)

    print("2/3 Batched ResNet50 encoding (600 images)...")
    res_np, res_ms = _batched_encode_resnet50(samples, batch_size=32)
    res_cbir, _ = eval_cbir_matrix(res_np, samples, "resnet50", res_ms)

    print("3/3 Spatial Descriptor encoding (600 images)...")
    sp_np, sp_ms = _encode_spatial(samples)
    sp_cbir, _ = eval_cbir_matrix(sp_np, samples, "spatial-descriptor", sp_ms)

    cbir_ab = [clip_cbir, res_cbir, sp_cbir]
    res_dir = os.path.join(ROOT, "benchmarks", "results")
    os.makedirs(res_dir, exist_ok=True)
    save_metrics_chart(tagging, cbir_ab, os.path.join(res_dir, "real_fashion_eval.png"))
    save_qualitative_grid(samples, qual, os.path.join(res_dir, "real_cbir_qualitative.png"))

    out = {
        "timestamp": datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "zero_shot_tagging": tagging,
        "real_cbir_ablation": cbir_ab,
        "charts": ["real_fashion_eval.png", "real_cbir_qualitative.png"],
    }
    json_path = os.path.join(res_dir, "real_fashion_results.json")
    with open(json_path, "w", encoding="utf-8") as f:
        json.dump(out, f, indent=2)
    print(json.dumps(out, indent=2))


if __name__ == "__main__":
    main()
