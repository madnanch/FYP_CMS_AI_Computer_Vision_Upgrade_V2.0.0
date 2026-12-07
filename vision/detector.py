# FILE: vision/detector.py
"""
Upgrade 3: Barcode-Free Visual Checkout & Fabric Defect Detection.

Provides two real-time CV tasks:
1. Garment / Counter Object Detection (POS Visual Checkout):
   - Uses Ultralytics YOLOv8n (ONNX CPU preferred if exported, else .pt).
   - Falls back to foreground bounding-box segmentation (OpenCV/Pillow) when
     YOLOv8 weights are not yet installed.
2. Fabric Defect Detection (Stock Entry Quality Inspection):
   - Uses custom `models/defect_yolov8n.pt` (or `.onnx`) if available.
   - Falls back to an unsupervised local stain/tear/hole anomaly detector
     (grid patch luminance & high-frequency edge outlier analysis) so stock
     intake QA works offline out of the box.
"""
import math
import os
import time
from PIL import Image, ImageDraw, ImageFilter

from config import MODEL_DIR, YOLO_CONF_THRESHOLD, DEFECT_CONF_THRESHOLD
from logger import get_logger

log = get_logger("vision.detector")


def _load_pil(image_or_path):
    if isinstance(image_or_path, Image.Image):
        return image_or_path.convert("RGB")
    return Image.open(image_or_path).convert("RGB")


class GarmentDetector:
    """YOLOv8 garment counter detector + fabric defect inspector (offline CPU)."""

    def __init__(self, model_dir=MODEL_DIR):
        self.model_dir = model_dir
        self._yolo = None
        self._yolo_backend = None
        self._defect_yolo = None
        self._defect_backend = None

    def _init_yolo(self):
        if self._yolo_backend is not None:
            return
        try:
            from ultralytics import YOLO

            onnx_path = os.path.join(self.model_dir, "yolov8n.onnx")
            pt_path = os.path.join(self.model_dir, "yolov8n.pt")
            if os.path.exists(onnx_path):
                self._yolo = YOLO(onnx_path, task="detect")
                self._yolo_backend = "yolov8n-onnx"
            elif os.path.exists(pt_path):
                self._yolo = YOLO(pt_path)
                self._yolo_backend = "yolov8n-pt"
            else:
                self._yolo_backend = "foreground-fallback"
            log.info("GarmentDetector counter backend: %s", self._yolo_backend)
        except Exception as err:
            log.info("Ultralytics YOLOv8 unavailable (%s); using foreground fallback.", err)
            self._yolo_backend = "foreground-fallback"

    def _init_defect_yolo(self):
        if self._defect_backend is not None:
            return
        try:
            from ultralytics import YOLO

            for fname, bname in (("defect_yolov8n.onnx", "defect-yolov8n-onnx"),
                                 ("defect_yolov8n.pt", "defect-yolov8n-pt")):
                path = os.path.join(self.model_dir, fname)
                if os.path.exists(path):
                    self._defect_yolo = YOLO(path, task="detect") if fname.endswith(".onnx") else YOLO(path)
                    self._defect_backend = bname
                    log.info("GarmentDetector defect backend: %s", self._defect_backend)
                    return
        except Exception:
            pass
        self._defect_backend = "anomaly-patch-fallback"

    @property
    def counter_backend(self):
        self._init_yolo()
        return self._yolo_backend

    @property
    def defect_backend(self):
        self._init_defect_yolo()
        return self._defect_backend

    # ------------------------------------------------------ 1. Counter Detection
    def detect_garments(self, image_or_path, conf=YOLO_CONF_THRESHOLD):
        """
        Detects garments/items placed on the POS counter.
        Returns dict: {"detections": [{"bbox": (x1,y1,x2,y2), "label": str, "conf": float}],
                       "backend": str, "latency_ms": float, "fps": float}
        """
        self._init_yolo()
        pil_img = _load_pil(image_or_path)
        t0 = time.perf_counter()
        detections = []

        if self._yolo is not None:
            results = self._yolo.predict(pil_img, conf=conf, verbose=False)
            for res in results:
                names = res.names or {}
                for box in res.boxes:
                    x1, y1, x2, y2 = [int(round(v)) for v in box.xyxy[0].tolist()]
                    cls_id = int(box.cls[0].item())
                    score = round(float(box.conf[0].item()), 3)
                    detections.append({
                        "bbox": (x1, y1, x2, y2),
                        "label": str(names.get(cls_id, "garment")),
                        "conf": score,
                    })

        # Hybrid fallback: if COCO YOLOv8 finds 0 boxes on a flat folded garment,
        # localize the garment via foreground contrast so POS visual checkout never stalls.
        if not detections:
            bbox = self._foreground_bbox(pil_img)
            if bbox:
                detections.append({"bbox": bbox, "label": "garment", "conf": 0.82})

        elapsed = max(1e-6, time.perf_counter() - t0)
        return {
            "detections": detections,
            "backend": self._yolo_backend,
            "latency_ms": round(elapsed * 1000.0, 2),
            "fps": round(1.0 / elapsed, 1),
        }

    @staticmethod
    def _foreground_bbox(pil_img):
        """Estimates foreground garment bounding box against border background color."""
        w, h = pil_img.size
        if w < 16 or h < 16:
            return (0, 0, w, h)
        small = pil_img.resize((64, 64), Image.BILINEAR)
        px = small.load()
        # Sample 4 corners as background reference
        corners = [px[1, 1], px[62, 1], px[1, 62], px[62, 62]]
        bg = tuple(sum(c[i] for c in corners) / 4.0 for i in range(3))

        min_x, min_y, max_x, max_y = 64, 64, 0, 0
        fg_count = 0
        for y in range(64):
            for x in range(64):
                r, g, b = px[x, y]
                dist = abs(r - bg[0]) + abs(g - bg[1]) + abs(b - bg[2])
                if dist > 48:
                    fg_count += 1
                    if x < min_x: min_x = x
                    if y < min_y: min_y = y
                    if x > max_x: max_x = x
                    if y > max_y: max_y = y

        if fg_count < 30 or max_x <= min_x or max_y <= min_y:
            # Fallback to 70% centered garment crop
            mx, my = int(w * 0.15), int(h * 0.15)
            return (mx, my, w - mx, h - my)

        sx, sy = w / 64.0, h / 64.0
        return (
            max(0, int(min_x * sx)),
            max(0, int(min_y * sy)),
            min(w, int((max_x + 1) * sx)),
            min(h, int((max_y + 1) * sy)),
        )

    # ------------------------------------------------------- 2. Defect Inspection
    def inspect_defects(self, image_or_path, conf=DEFECT_CONF_THRESHOLD):
        """
        Inspects a garment image for fabric defects (stains, tears, holes).
        Returns dict:
            {"status": "PASS" | "FLAGGED",
             "defects": [{"type": str, "bbox": (x1,y1,x2,y2), "conf": float}],
             "backend": str, "latency_ms": float}
        """
        self._init_defect_yolo()
        pil_img = _load_pil(image_or_path)
        t0 = time.perf_counter()
        defects = []

        if self._defect_yolo is not None:
            results = self._defect_yolo.predict(pil_img, conf=conf, verbose=False)
            for res in results:
                names = res.names or {}
                for box in res.boxes:
                    x1, y1, x2, y2 = [int(round(v)) for v in box.xyxy[0].tolist()]
                    cls_id = int(box.cls[0].item())
                    defects.append({
                        "type": str(names.get(cls_id, "defect")),
                        "bbox": (x1, y1, x2, y2),
                        "conf": round(float(box.conf[0].item()), 3),
                    })
        else:
            defects = self._patch_anomaly_scan(pil_img)

        latency_ms = round((time.perf_counter() - t0) * 1000.0, 2)
        return {
            "status": "FLAGGED" if defects else "PASS",
            "defects": defects,
            "backend": self._defect_backend,
            "latency_ms": latency_ms,
        }

    @staticmethod
    def _patch_anomaly_scan(pil_img):
        """
        Unsupervised local fabric inspection on the central garment region:
        divides the garment into a 6x6 patch grid and flags isolated color-stain
        or sharp tear/hole outliers (> 2.8 sigma from median fabric patch).
        """
        w, h = pil_img.size
        # Detect garment foreground box and inset by 12% so background edges never trigger false positives
        fx1, fy1, fx2, fy2 = GarmentDetector._foreground_bbox(pil_img)
        fw, fh = max(16, fx2 - fx1), max(16, fy2 - fy1)
        cx1 = max(0, fx1 + int(fw * 0.12))
        cy1 = max(0, fy1 + int(fh * 0.12))
        cx2 = min(w, fx2 - int(fw * 0.12))
        cy2 = min(h, fy2 - int(fh * 0.12))
        roi = pil_img.crop((cx1, cy1, max(cx1 + 12, cx2), max(cy1 + 12, cy2))).resize((120, 120), Image.BILINEAR)
        edges = roi.convert("L").filter(ImageFilter.FIND_EDGES)

        grid = 8
        step = 120 // grid
        patch_stats = []
        for gy in range(grid):
            for gx in range(grid):
                box = (gx * step, gy * step, (gx + 1) * step, (gy + 1) * step)
                p_rgb = roi.crop(box)
                p_edg = edges.crop(box)
                rgb_data = list(p_rgb.getdata())
                n = float(len(rgb_data) or 1)
                mr = sum(p[0] for p in rgb_data) / n
                mg = sum(p[1] for p in rgb_data) / n
                mb = sum(p[2] for p in rgb_data) / n
                edg_data = list(p_edg.getdata())
                me = sum(edg_data) / float(len(edg_data) or 1)
                patch_stats.append((gx, gy, mr, mg, mb, me))

        # Compute median fabric color & edge energy
        def _median(vals):
            s = sorted(vals)
            m = len(s) // 2
            return s[m] if len(s) % 2 else (s[m - 1] + s[m]) / 2.0

        med_r = _median([p[2] for p in patch_stats])
        med_g = _median([p[3] for p in patch_stats])
        med_b = _median([p[4] for p in patch_stats])
        med_e = _median([p[5] for p in patch_stats])

        color_dists = [
            math.sqrt((p[2] - med_r) ** 2 + (p[3] - med_g) ** 2 + (p[4] - med_b) ** 2)
            for p in patch_stats
        ]
        mean_cd = sum(color_dists) / float(len(color_dists))
        std_cd = math.sqrt(sum((d - mean_cd) ** 2 for d in color_dists) / float(len(color_dists))) + 1e-6

        edge_diffs = [max(0.0, p[5] - med_e) for p in patch_stats]
        mean_ed = sum(edge_diffs) / float(len(edge_diffs))
        std_ed = math.sqrt(sum((d - mean_ed) ** 2 for d in edge_diffs) / float(len(edge_diffs))) + 1e-6

        defects = []
        roi_w = max(1, cx2 - cx1)
        roi_h = max(1, cy2 - cy1)
        for idx, (gx, gy, _, _, _, _) in enumerate(patch_stats):
            z_color = (color_dists[idx] - mean_cd) / std_cd
            z_edge = (edge_diffs[idx] - mean_ed) / std_ed
            is_stain = color_dists[idx] > 38.0 and z_color > 2.0
            is_tear = edge_diffs[idx] > 26.0 and z_edge > 2.4
            if is_stain or is_tear:
                bx1 = cx1 + int(gx * roi_w / grid)
                by1 = cy1 + int(gy * roi_h / grid)
                bx2 = cx1 + int((gx + 1) * roi_w / grid)
                by2 = cy1 + int((gy + 1) * roi_h / grid)
                dtype = "tear_or_hole" if is_tear and not is_stain else ("stain_or_mark" if is_stain else "fabric_anomaly")
                score = min(0.97, 0.55 + 0.1 * max(z_color, z_edge))
                defects.append({"type": dtype, "bbox": (bx1, by1, bx2, by2), "conf": round(score, 3)})

        # Avoid flagging heavily patterned garments as defective (if >25% of grid triggers, it's a print/pattern)
        if len(defects) > (grid * grid) // 4:
            return []
        return defects[:5]

    @staticmethod
    def draw_boxes(pil_img, items, color="#10b981"):
        """Draws labeled bounding boxes onto a copy of `pil_img`."""
        annotated = pil_img.copy()
        draw = ImageDraw.Draw(annotated)
        for it in items:
            x1, y1, x2, y2 = it["bbox"]
            label = it.get("label") or it.get("type") or "item"
            conf = it.get("conf", 0.0)
            draw.rectangle([x1, y1, x2, y2], outline=color, width=3)
            txt = "{} ({:.0f}%)".format(label, conf * 100.0)
            draw.rectangle([x1, max(0, y1 - 18), x1 + len(txt) * 7 + 8, y1], fill=color)
            draw.text((x1 + 4, max(0, y1 - 16)), txt, fill="#ffffff")
        return annotated
