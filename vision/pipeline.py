# FILE: vision/pipeline.py
"""
Unified thread-safe VisionPipeline facade connecting Tkinter panels to:
- Upgrade 1: ApparelTagger (auto-fill Category, Season, Color, Apparel Type)
- Upgrade 2: VisualSearchEngine (Top-5 CBIR search in POS)
- Upgrade 3: GarmentDetector (YOLOv8 visual checkout & stock-intake defect QA)
"""
import datetime
import os
import threading
from PIL import Image

from config import IMAGE_DIR, CBIR_TOP_K
from vision.tagger import ApparelTagger
from vision.cbir import VisualSearchEngine
from vision.detector import GarmentDetector
from logger import get_logger

log = get_logger("vision.pipeline")


class VisionPipeline:
    """Central offline CV orchestrator with lazy-loaded sub-engines."""

    def __init__(self, db):
        self.db = db
        self._tagger = None
        self._cbir = None
        self._detector = None

    @property
    def tagger(self):
        if self._tagger is None:
            self._tagger = ApparelTagger()
        return self._tagger

    @property
    def cbir(self):
        if self._cbir is None:
            self._cbir = VisualSearchEngine(self.db)
        return self._cbir

    @property
    def detector(self):
        if self._detector is None:
            self._detector = GarmentDetector()
        return self._detector

    # ------------------------------------------------------------ photo storage
    @staticmethod
    def save_item_image(pil_img, item_id=None, prefix="item"):
        os.makedirs(IMAGE_DIR, exist_ok=True)
        stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S_%f")[:-3]
        tag = "{}_{}".format(prefix, item_id) if item_id else prefix
        path = os.path.join(IMAGE_DIR, "{}_{}.jpg".format(tag, stamp))
        img = pil_img.convert("RGB")
        img.thumbnail((800, 800), Image.BILINEAR)
        img.save(path, format="JPEG", quality=88)
        return path

    # ------------------------------------------------------------ sync APIs
    def auto_tag(self, image_or_path):
        """Upgrade 1: Predicts category, season, color & apparel_type."""
        return self.tagger.predict(image_or_path)

    def index_item_photo(self, item_id, image_path):
        """Extracts & saves item visual embedding in SQLite."""
        return self.cbir.index_item(item_id, image_path)

    def visual_search(self, image_or_path, top_k=CBIR_TOP_K, in_stock_only=True):
        """Upgrade 2: Retrieves Top-K visually similar garments in stock."""
        return self.cbir.search_similar(image_or_path, top_k=top_k, in_stock_only=in_stock_only)

    def visual_checkout(self, image_or_path, top_k=3):
        """
        Upgrade 3 (POS): Detects garments on the counter via YOLOv8, crops each
        detected ROI, and matches against in-stock catalog embeddings.
        """
        pil_img = image_or_path if isinstance(image_or_path, Image.Image) else Image.open(image_or_path).convert("RGB")
        det = self.detector.detect_garments(pil_img)
        matched_rois = []
        for d in det["detections"]:
            x1, y1, x2, y2 = d["bbox"]
            crop = pil_img.crop((x1, y1, max(x1 + 8, x2), max(y1 + 8, y2)))
            search = self.cbir.search_similar(crop, top_k=top_k, in_stock_only=True)
            matched_rois.append({
                "detection": d,
                "matches": search["results"],
                "search_latency_ms": search["latency_ms"],
            })
        return {
            "backend": det["backend"],
            "cbir_backend": self.cbir.backend_name,
            "latency_ms": det["latency_ms"],
            "fps": det["fps"],
            "rois": matched_rois,
            "annotated_image": self.detector.draw_boxes(pil_img, det["detections"], color="#10b981"),
        }

    def inspect_stock_quality(self, image_or_path, item_id=None, user=None, save_log=True):
        """
        Upgrade 3 (Stock Entry): Runs fabric defect detection and optionally
        persists the PASS/FLAGGED record to SQLite `quality_checks`.
        """
        pil_img = image_or_path if isinstance(image_or_path, Image.Image) else Image.open(image_or_path).convert("RGB")
        res = self.detector.inspect_defects(pil_img)
        color = "#dc2626" if res["status"] == "FLAGGED" else "#10b981"
        res["annotated_image"] = self.detector.draw_boxes(pil_img, res["defects"], color=color)
        if save_log and item_id is not None:
            saved_path = self.save_item_image(pil_img, item_id=item_id, prefix="qa")
            res["image_path"] = saved_path
            self.db.add_quality_check(
                item_id=item_id,
                status=res["status"],
                defects=res["defects"],
                image_path=saved_path,
                checked_by=user,
            )
        return res

    # ----------------------------------------------------------- async helper
    @staticmethod
    def run_async(tk_widget, fn, on_done, on_error=None):
        """Runs a CV function in a daemon thread and delivers result safely on Tkinter main thread."""
        def _worker():
            try:
                out = fn()
                if tk_widget.winfo_exists():
                    tk_widget.after(0, lambda: on_done(out))
            except Exception as err:
                log.exception("Async CV task failed")
                if on_error and tk_widget.winfo_exists():
                    tk_widget.after(0, lambda e=err: on_error(e))

        threading.Thread(target=_worker, daemon=True).start()
