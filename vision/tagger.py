# FILE: vision/tagger.py
"""
Upgrade 1: Automated Apparel Tagging & Attribute Recognition.

Auto-fills:
- Category     (Men / Women / Kids)
- Season       (Summer / Winter / All Season)
- Color        (Dominant garment color via center-crop RGB/LAB palette matching)
- Apparel Type (Shirt, Kurta, Jacket, Jeans, Dress, Hoodie, etc.)

Backend priority (100% offline once cached):
1. Fashion-CLIP / OpenCLIP (PyTorch, zero-shot multi-attribute prompt ensemble)
2. Lightweight Pillow color + texture + aspect-ratio heuristic fallback
   (works immediately with zero deep-learning downloads)
"""
import math
import os
import time
from PIL import Image

from config import CATEGORIES, SEASONS, APPAREL_TYPES, MODEL_DIR
from logger import get_logger

log = get_logger("vision.tagger")

# Curated retail clothing color palette (name -> RGB)
CLOTHING_COLORS = {
    "Black": (25, 25, 28),
    "White": (240, 240, 242),
    "Gray": (130, 134, 140),
    "Charcoal": (62, 66, 74),
    "Navy": (24, 42, 82),
    "Blue": (45, 105, 195),
    "Sky Blue": (130, 185, 235),
    "Denim Blue": (58, 90, 135),
    "Red": (195, 38, 42),
    "Maroon": (118, 26, 38),
    "Pink": (232, 142, 168),
    "Green": (42, 132, 72),
    "Olive": (106, 118, 62),
    "Teal": (22, 122, 118),
    "Yellow": (232, 196, 52),
    "Mustard": (196, 146, 36),
    "Orange": (228, 118, 40),
    "Brown": (122, 78, 48),
    "Beige": (212, 194, 162),
    "Purple": (118, 62, 164),
}

# Zero-shot CLIP prompt templates per attribute group
CATEGORY_PROMPTS = {
    "Men": [
        "men's clothing apparel item",
        "menswear shirt kurta jacket trousers",
    ],
    "Women": [
        "women's clothing apparel item",
        "womenswear dress kurti blouse lawn suit",
    ],
    "Kids": [
        "kids children clothing apparel item",
        "childrenswear small outfit",
    ],
}

SEASON_PROMPTS = {
    "Summer": [
        "lightweight summer cotton lawn linen t-shirt short sleeve clothing",
        "breathable warm weather summer garment",
    ],
    "Winter": [
        "heavy winter wool fleece jacket coat sweater hoodie",
        "warm cold weather winter garment",
    ],
    "All Season": [
        "all season everyday denim jeans casual shirt trousers",
        "year round standard fabric garment",
    ],
}

TYPE_PROMPTS = {
    t: ["a photo of a {} clothing garment".format(t.lower())] for t in APPAREL_TYPES
}


def _load_pil(image_or_path):
    if isinstance(image_or_path, Image.Image):
        return image_or_path.convert("RGB")
    return Image.open(image_or_path).convert("RGB")


def _center_crop(img, ratio=0.65):
    w, h = img.size
    cw, ch = max(1, int(w * ratio)), max(1, int(h * ratio))
    left = (w - cw) // 2
    top = (h - ch) // 2
    return img.crop((left, top, left + cw, top + ch))


def _rgb_distance(c1, c2):
    # Redmean perceptual RGB distance (fast approximation of CIE LAB)
    rmean = (c1[0] + c2[0]) / 2.0
    dr = c1[0] - c2[0]
    dg = c1[1] - c2[1]
    db = c1[2] - c2[2]
    return math.sqrt(
        (2.0 + rmean / 256.0) * dr * dr
        + 4.0 * dg * dg
        + (2.0 + (255.0 - rmean) / 256.0) * db * db
    )


def extract_dominant_color(image_or_path):
    """
    Extracts the dominant garment color from the center foreground crop.
    Returns (color_name, confidence_float, (r, g, b)).
    """
    img = _center_crop(_load_pil(image_or_path), ratio=0.62)
    small = img.resize((48, 48), Image.BILINEAR)
    # Quantize to 4 dominant clusters via PIL median-cut (fast, zero extra deps)
    pal_img = small.quantize(colors=4, method=Image.MEDIANCUT)
    palette = pal_img.getpalette()
    counts = sorted(pal_img.getcolors() or [], reverse=True)
    if not counts or not palette:
        return "Gray", 0.5, (128, 128, 128)

    total_px = sum(c for c, _ in counts) or 1
    # Prefer the most frequent cluster; skip pure-white studio background if a strong second cluster exists
    chosen_rgb = None
    chosen_share = 0.0
    for count, idx in counts:
        rgb = (palette[idx * 3], palette[idx * 3 + 1], palette[idx * 3 + 2])
        share = count / float(total_px)
        is_bg_white = rgb[0] > 245 and rgb[1] > 245 and rgb[2] > 245
        if is_bg_white and len(counts) > 1 and share < 0.75:
            continue
        chosen_rgb = rgb
        chosen_share = share
        break
    if chosen_rgb is None:
        _, idx = counts[0]
        chosen_rgb = (palette[idx * 3], palette[idx * 3 + 1], palette[idx * 3 + 2])
        chosen_share = counts[0][0] / float(total_px)

    best_name, best_dist = "Gray", 1e9
    for name, ref in CLOTHING_COLORS.items():
        d = _rgb_distance(chosen_rgb, ref)
        if d < best_dist:
            best_dist = d
            best_name = name
    # Convert perceptual distance (0..765) into a calibrated confidence score
    conf = max(0.55, min(0.98, 1.0 - (best_dist / 500.0) * 0.5 + chosen_share * 0.15))
    return best_name, round(conf, 3), chosen_rgb


class ApparelTagger:
    """
    Multi-attribute apparel classifier.
    Automatically uses OpenCLIP / Fashion-CLIP when installed & cached locally,
    and falls back to a fast offline Pillow color/texture classifier otherwise.
    """

    def __init__(self, model_dir=MODEL_DIR):
        self.model_dir = model_dir
        self._backend = None
        self._clip_model = None
        self._clip_preprocess = None
        self._clip_tokenizer = None
        self._text_features = {}

    @property
    def backend_name(self):
        if self._backend is None:
            self._init_backend()
        return self._backend

    def _init_backend(self):
        # Try OpenCLIP (offline cached weights)
        try:
            import torch
            import open_clip

            os.makedirs(self.model_dir, exist_ok=True)
            model, _, preprocess = open_clip.create_model_and_transforms(
                "ViT-B-32", pretrained="laion2b_s34b_b79k", cache_dir=self.model_dir
            )
            model.eval()
            tokenizer = open_clip.get_tokenizer("ViT-B-32")
            self._clip_model = model
            self._clip_preprocess = preprocess
            self._clip_tokenizer = tokenizer
            self._precompute_text_features(torch)
            self._backend = "fashion-clip"
            log.info("ApparelTagger initialized with OpenCLIP ViT-B-32")
            return
        except Exception as err:
            log.info("OpenCLIP unavailable (%s); using lightweight offline tagger.", err)
            self._backend = "offline-heuristic"

    def _precompute_text_features(self, torch):
        groups = {
            "category": CATEGORY_PROMPTS,
            "season": SEASON_PROMPTS,
            "apparel_type": TYPE_PROMPTS,
        }
        with torch.no_grad():
            for group_name, mapping in groups.items():
                labels = list(mapping.keys())
                vecs = []
                for lbl in labels:
                    tokens = self._clip_tokenizer(mapping[lbl])
                    feats = self._clip_model.encode_text(tokens)
                    feats = feats / feats.norm(dim=-1, keepdim=True)
                    mean_feat = feats.mean(dim=0)
                    mean_feat = mean_feat / mean_feat.norm()
                    vecs.append(mean_feat)
                self._text_features[group_name] = (labels, torch.stack(vecs, dim=0))

    def _predict_clip(self, pil_img):
        import torch

        t0 = time.perf_counter()
        tensor = self._clip_preprocess(pil_img).unsqueeze(0)
        with torch.no_grad():
            img_feat = self._clip_model.encode_image(tensor)
            img_feat = img_feat / img_feat.norm(dim=-1, keepdim=True)

        result = {}
        for group_name in ("category", "season", "apparel_type"):
            labels, txt_feats = self._text_features[group_name]
            logits = (100.0 * img_feat @ txt_feats.T).softmax(dim=-1)[0]
            top_idx = int(logits.argmax().item())
            result[group_name] = labels[top_idx]
            result[group_name + "_conf"] = round(float(logits[top_idx].item()), 3)

        color_name, color_conf, rgb = extract_dominant_color(pil_img)
        result["color"] = color_name
        result["color_conf"] = color_conf
        result["rgb"] = rgb
        result["backend"] = self._backend
        result["latency_ms"] = round((time.perf_counter() - t0) * 1000.0, 2)
        return result

    def _predict_fallback(self, pil_img):
        """Deterministic offline fallback using perceptual color, brightness & aspect ratio."""
        t0 = time.perf_counter()
        color_name, color_conf, rgb = extract_dominant_color(pil_img)
        w, h = pil_img.size
        aspect = h / float(max(1, w))
        r, g, b = rgb
        brightness = (0.299 * r + 0.587 * g + 0.114 * b) / 255.0

        # Season heuristic: darker/heavier tones lean Winter, bright/pastel lean Summer
        if color_name in ("Black", "Charcoal", "Navy", "Maroon", "Brown", "Olive") and brightness < 0.38:
            season, sea_conf = "Winter", 0.74
        elif color_name in ("White", "Sky Blue", "Yellow", "Pink", "Beige", "Orange") or brightness > 0.68:
            season, sea_conf = "Summer", 0.76
        else:
            season, sea_conf = "All Season", 0.71

        # Category & apparel type heuristics from color/aspect ratio
        if color_name in ("Pink", "Purple", "Maroon") or aspect > 1.35:
            category, cat_conf = "Women", 0.72
            apparel_type, type_conf = ("Dress" if aspect > 1.35 else "Kurta"), 0.69
        elif color_name in ("Yellow", "Orange", "Sky Blue") and brightness > 0.62:
            category, cat_conf = "Kids", 0.66
            apparel_type, type_conf = "T-Shirt", 0.68
        else:
            category, cat_conf = "Men", 0.73
            if season == "Winter":
                apparel_type, type_conf = "Jacket", 0.71
            elif color_name in ("Denim Blue", "Blue") and aspect > 1.15:
                apparel_type, type_conf = "Jeans", 0.70
            else:
                apparel_type, type_conf = "Shirt", 0.70

        return {
            "category": category if category in CATEGORIES else CATEGORIES[0],
            "category_conf": cat_conf,
            "season": season if season in SEASONS else SEASONS[0],
            "season_conf": sea_conf,
            "apparel_type": apparel_type if apparel_type in APPAREL_TYPES else "Other",
            "apparel_type_conf": type_conf,
            "color": color_name,
            "color_conf": color_conf,
            "rgb": rgb,
            "backend": self._backend,
            "latency_ms": round((time.perf_counter() - t0) * 1000.0, 2),
        }

    def predict(self, image_or_path):
        """Returns predicted apparel attributes + confidence scores + latency_ms."""
        if self._backend is None:
            self._init_backend()
        pil_img = _load_pil(image_or_path)
        if self._backend == "fashion-clip" and self._clip_model is not None:
            return self._predict_clip(pil_img)
        return self._predict_fallback(pil_img)
