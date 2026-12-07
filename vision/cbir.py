# FILE: vision/cbir.py
"""
Upgrade 2: Content-Based Image Retrieval (CBIR) — Visual Search & "Find Similar".

Extracts L2-normalized image embeddings and retrieves the Top-K (default 5)
visually similar garments in stock via cosine similarity.

Backend priority (100% offline once cached):
1. OpenCLIP / Fashion-CLIP ViT-B-32 (512-d)
2. TorchVision ResNet50 penultimate features (2048-d)
3. Spatial HSV/RGB + Edge Descriptor (144-d, pure Pillow + stdlib, zero downloads)

Index backend:
- FAISS IndexFlatIP when `faiss-cpu` is installed
- Pure NumPy matrix multiply (or pure Python dot product) fallback
"""
import math
import os
import struct
import time
from PIL import Image, ImageFilter

from config import CBIR_TOP_K, MODEL_DIR
from logger import get_logger

log = get_logger("vision.cbir")


def _load_pil(image_or_path):
    if isinstance(image_or_path, Image.Image):
        return image_or_path.convert("RGB")
    return Image.open(image_or_path).convert("RGB")


def pack_vector(vec):
    """Packs a float sequence into compact float32 bytes for SQLite BLOB storage."""
    return struct.pack("<{}f".format(len(vec)), *[float(x) for x in vec])


def unpack_vector(blob, dim):
    """Unpacks float32 bytes back into a tuple of floats."""
    return struct.unpack("<{}f".format(int(dim)), blob)


def l2_normalize(vec):
    norm = math.sqrt(sum(x * x for x in vec))
    if norm <= 1e-12:
        return [0.0] * len(vec)
    return [x / norm for x in vec]


def cosine_similarity(a, b):
    if len(a) != len(b):
        return 0.0
    return sum(x * y for x, y in zip(a, b))


class VisualSearchEngine:
    """Offline CBIR engine backed by SQLite `item_embeddings` (and optional FAISS)."""

    def __init__(self, db, preferred_backend="auto", model_dir=MODEL_DIR):
        self.db = db
        self.preferred_backend = preferred_backend
        self.model_dir = model_dir
        self._backend = None
        self._model = None
        self._preprocess = None

    @property
    def backend_name(self):
        if self._backend is None:
            self._init_backend()
        return self._backend

    def _init_backend(self):
        order = (
            [self.preferred_backend]
            if self.preferred_backend in ("fashion-clip", "resnet50", "spatial-descriptor")
            else ["fashion-clip", "resnet50", "spatial-descriptor"]
        )
        for choice in order:
            if choice == "fashion-clip" and self._try_load_clip():
                return
            if choice == "resnet50" and self._try_load_resnet50():
                return
            if choice == "spatial-descriptor":
                self._backend = "spatial-descriptor"
                log.info("VisualSearchEngine initialized with 144-d offline spatial descriptor")
                return
        self._backend = "spatial-descriptor"

    def _try_load_clip(self):
        try:
            import open_clip

            os.makedirs(self.model_dir, exist_ok=True)
            model, _, preprocess = open_clip.create_model_and_transforms(
                "ViT-B-32", pretrained="laion2b_s34b_b79k", cache_dir=self.model_dir
            )
            model.eval()
            self._model = model
            self._preprocess = preprocess
            self._backend = "fashion-clip"
            log.info("VisualSearchEngine initialized with OpenCLIP ViT-B-32 (512-d)")
            return True
        except Exception as err:
            log.debug("OpenCLIP backend skipped: %s", err)
            return False

    def _try_load_resnet50(self):
        try:
            import torch
            import torchvision.models as models
            import torchvision.transforms as T_vis

            os.environ["TORCH_HOME"] = self.model_dir
            try:
                weights = models.ResNet50_Weights.DEFAULT
                net = models.resnet50(weights=weights)
            except AttributeError:
                net = models.resnet50(pretrained=True)
            net.fc = torch.nn.Identity()
            net.eval()
            self._model = net
            self._preprocess = T_vis.Compose([
                T_vis.Resize(256),
                T_vis.CenterCrop(224),
                T_vis.ToTensor(),
                T_vis.Normalize(mean=[0.485, 0.456, 0.406], std=[0.229, 0.224, 0.225]),
            ])
            self._backend = "resnet50"
            log.info("VisualSearchEngine initialized with ResNet50 (2048-d)")
            return True
        except Exception as err:
            log.debug("ResNet50 backend skipped: %s", err)
            return False

    # --------------------------------------------------------- embedding extraction
    def extract_embedding(self, image_or_path):
        """
        Extracts an L2-normalized embedding vector from an image.
        Returns (vector_list, latency_ms).
        """
        if self._backend is None:
            self._init_backend()
        pil_img = _load_pil(image_or_path)
        t0 = time.perf_counter()

        if self._backend == "fashion-clip" and self._model is not None:
            import torch

            tensor = self._preprocess(pil_img).unsqueeze(0)
            with torch.no_grad():
                feat = self._model.encode_image(tensor)
                feat = feat / feat.norm(dim=-1, keepdim=True)
            vec = feat[0].cpu().tolist()
        elif self._backend == "resnet50" and self._model is not None:
            import torch

            tensor = self._preprocess(pil_img).unsqueeze(0)
            with torch.no_grad():
                feat = self._model(tensor)
                feat = feat / feat.norm(dim=-1, keepdim=True)
            vec = feat[0].cpu().tolist()
        else:
            vec = self._extract_spatial_descriptor(pil_img)

        latency_ms = round((time.perf_counter() - t0) * 1000.0, 2)
        return vec, latency_ms

    @staticmethod
    def _extract_spatial_descriptor(pil_img):
        """
        144-d offline garment descriptor combining:
        - Global RGB 16-bin color histogram (48-d)
        - 2x2 spatial grid HSV color histograms (64-d)
        - Center-crop edge/texture histogram via FIND_EDGES (32-d)
        Works purely with Pillow + stdlib and captures color, layout & fabric texture.
        """
        img = pil_img.resize((128, 128), Image.BILINEAR)
        vec = []

        # 1. Global RGB histogram (3 channels x 16 bins = 48)
        rgb_hist = img.histogram()
        for ch in range(3):
            base = ch * 256
            for b in range(16):
                vec.append(float(sum(rgb_hist[base + b * 16: base + (b + 1) * 16])))

        # 2. 2x2 spatial HSV histograms (4 cells x 16 bins = 64)
        hsv = img.convert("HSV")
        for gy in (0, 64):
            for gx in (0, 64):
                cell = hsv.crop((gx, gy, gx + 64, gy + 64))
                chist = cell.histogram()
                # Hue (8 bins) + Saturation (4 bins) + Value (4 bins)
                for b in range(8):
                    vec.append(float(sum(chist[b * 32: (b + 1) * 32])))
                for b in range(4):
                    vec.append(float(sum(chist[256 + b * 64: 256 + (b + 1) * 64])))
                for b in range(4):
                    vec.append(float(sum(chist[512 + b * 64: 512 + (b + 1) * 64])))

        # 3. Center-crop edge texture histogram (32 bins)
        center = img.crop((24, 24, 104, 104)).convert("L").filter(ImageFilter.FIND_EDGES)
        ehist = center.histogram()
        for b in range(32):
            vec.append(float(sum(ehist[b * 8: (b + 1) * 8])))

        return l2_normalize(vec)

    # ------------------------------------------------------------ index & search
    def index_item(self, item_id, image_path):
        """Extracts and persists an item's visual embedding in SQLite."""
        vec, latency_ms = self.extract_embedding(image_path)
        self.db.upsert_item_embedding(
            item_id=item_id,
            model_name=self.backend_name,
            vector_bytes=pack_vector(vec),
            dim=len(vec),
            image_path=image_path,
        )
        return {"item_id": item_id, "model": self.backend_name, "dim": len(vec), "latency_ms": latency_ms}

    def reindex_all(self):
        """Re-indexes all active items that have a valid image_path on disk."""
        rows = self.db.search_items()
        indexed = 0
        for r in rows:
            img_path = r["image_path"] if "image_path" in r.keys() else ""
            if img_path and os.path.exists(img_path):
                self.index_item(r["id"], img_path)
                indexed += 1
        return indexed

    def search_similar(self, image_or_path, top_k=CBIR_TOP_K, in_stock_only=True):
        """
        Retrieves the Top-K visually similar garments in stock via cosine similarity.
        Returns dict: {"results": [...], "backend": str, "latency_ms": float, "index_size": int}
        """
        query_vec, extract_ms = self.extract_embedding(image_or_path)
        t_search = time.perf_counter()

        rows = self.db.get_item_embeddings(model_name=self.backend_name, in_stock_only=in_stock_only)
        if not rows:
            return {
                "results": [],
                "backend": self.backend_name,
                "latency_ms": extract_ms,
                "index_size": 0,
            }

        dim = len(query_vec)
        candidates = [r for r in rows if int(r["dim"]) == dim]
        if not candidates:
            return {
                "results": [],
                "backend": self.backend_name,
                "latency_ms": extract_ms,
                "index_size": 0,
            }

        scores = self._score_candidates(query_vec, candidates, dim)
        ranked = sorted(zip(scores, candidates), key=lambda pair: pair[0], reverse=True)[:top_k]

        results = []
        for score, r in ranked:
            results.append({
                "item_id": r["item_id"],
                "name": r["name"],
                "category": r["category"],
                "season": r["season"],
                "color": r.get("color") or "",
                "apparel_type": r.get("apparel_type") or "",
                "sale_price": r["sale_price"],
                "stock": r["stock"],
                "image_path": r.get("image_path") or "",
                "similarity": round(max(0.0, min(1.0, float(score))), 4),
            })

        total_ms = round(extract_ms + (time.perf_counter() - t_search) * 1000.0, 2)
        return {
            "results": results,
            "backend": self.backend_name,
            "latency_ms": total_ms,
            "index_size": len(candidates),
        }

    @staticmethod
    def _score_candidates(query_vec, candidates, dim):
        """Uses FAISS IndexFlatIP if installed, else NumPy dot, else pure Python."""
        vectors = [unpack_vector(c["vector"], dim) for c in candidates]
        try:
            import numpy as np

            mat = np.asarray(vectors, dtype=np.float32)
            q = np.asarray(query_vec, dtype=np.float32).reshape(1, -1)
            try:
                import faiss

                index = faiss.IndexFlatIP(dim)
                index.add(mat)
                dists, idxs = index.search(q, len(candidates))
                out = [0.0] * len(candidates)
                for rank_i, cand_i in enumerate(idxs[0]):
                    if cand_i >= 0:
                        out[int(cand_i)] = float(dists[0][rank_i])
                return out
            except ImportError:
                return (mat @ q.T).ravel().tolist()
        except ImportError:
            return [cosine_similarity(query_vec, v) for v in vectors]
