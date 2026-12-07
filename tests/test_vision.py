# FILE: tests/test_vision.py
"""
Offline unit tests for the vision/ package & production DB upgrades.
Runs without a physical webcam or internet access using synthetic PIL images.
"""
import os
import shutil
import tempfile
import unittest
from PIL import Image, ImageDraw

from database import DBManager
from vision.tagger import ApparelTagger, extract_dominant_color, CLOTHING_COLORS
from vision.cbir import VisualSearchEngine
from vision.detector import GarmentDetector
from vision.pipeline import VisionPipeline


def _solid_garment(rgb, size=(200, 200), defect=None):
    img = Image.new("RGB", size, (240, 242, 245))
    draw = ImageDraw.Draw(img)
    w, h = size
    draw.rectangle((int(w * 0.18), int(h * 0.18), int(w * 0.82), int(h * 0.82)), fill=rgb)
    if defect == "stain":
        draw.ellipse((w // 2 - 14, h // 2 - 14, w // 2 + 14, h // 2 + 14),
                     fill=(255 - rgb[0], max(0, 255 - rgb[1] - 40), max(0, 255 - rgb[2] - 80)))
    return img


class TestVisionAndProductionDB(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="cms_vis_test_")
        self.db_path = os.path.join(self.tmp, "test.db")
        self.db = DBManager(self.db_path)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_dominant_color_and_autotag(self):
        red_img = _solid_garment(CLOTHING_COLORS["Red"])
        cname, conf, _ = extract_dominant_color(red_img)
        self.assertEqual(cname, "Red")
        self.assertGreater(conf, 0.5)

        tagger = ApparelTagger()
        pred = tagger.predict(red_img)
        for key in ("category", "season", "apparel_type", "color", "latency_ms", "backend"):
            self.assertIn(key, pred)
        self.assertEqual(pred["color"], "Red")

    def test_cbir_top5_visual_search(self):
        cbir = VisualSearchEngine(self.db)
        colors = [("Navy Jacket", "Navy"), ("Red Hoodie", "Red"), ("Green Shirt", "Green"),
                  ("Yellow Tee", "Yellow"), ("Purple Dress", "Purple"), ("Black Jeans", "Black")]
        ids = {}
        for name, col in colors:
            p = os.path.join(self.tmp, "{}.jpg".format(col))
            _solid_garment(CLOTHING_COLORS[col]).save(p, quality=95)
            iid = self.db.add_item(name, "Men", "All Season", 800, 1200, opening_stock=5,
                                   color=col, apparel_type="Shirt", image_path=p)
            cbir.index_item(iid, p)
            ids[col] = iid

        res = cbir.search_similar(_solid_garment(CLOTHING_COLORS["Red"]), top_k=5, in_stock_only=True)
        self.assertEqual(res["index_size"], 6)
        self.assertEqual(len(res["results"]), 5)
        self.assertEqual(res["results"][0]["item_id"], ids["Red"])
        self.assertGreater(res["results"][0]["similarity"], 0.9)

    def test_detector_counter_and_fabric_defect_qa(self):
        detector = GarmentDetector()
        clean = _solid_garment(CLOTHING_COLORS["Navy"])
        det = detector.detect_garments(clean)
        self.assertGreaterEqual(len(det["detections"]), 1)
        self.assertGreater(det["fps"], 0)

        qa_clean = detector.inspect_defects(clean)
        self.assertEqual(qa_clean["status"], "PASS")

        stained = _solid_garment(CLOTHING_COLORS["Navy"], defect="stain")
        qa_bad = detector.inspect_defects(stained)
        self.assertEqual(qa_bad["status"], "FLAGGED")
        self.assertGreaterEqual(len(qa_bad["defects"]), 1)

    def test_pipeline_quality_log_audit_and_backup(self):
        iid = self.db.add_item("Navy Kurta", "Men", "Winter", 1000, 1500, opening_stock=4,
                               color="Navy", apparel_type="Kurta")
        pipe = VisionPipeline(self.db)
        res = pipe.inspect_stock_quality(_solid_garment(CLOTHING_COLORS["Navy"]),
                                         item_id=iid, user="admin", save_log=True)
        self.assertEqual(res["status"], "PASS")
        checks = self.db.recent_quality_checks(5)
        self.assertEqual(len(checks), 1)
        self.assertEqual(checks[0]["item_id"], iid)
        self.assertEqual(checks[0]["status"], "PASS")

        # Audit log + DB backup
        self.db.log_audit("admin", "TEST", "items", "unit test")
        logs = self.db.recent_audit_logs(5)
        self.assertEqual(len(logs), 1)
        bkp_dir = os.path.join(self.tmp, "backups")
        bkp_path = self.db.create_backup(backup_dir=bkp_dir, keep=3)
        self.assertTrue(os.path.exists(bkp_path))

        # Verify Purchase QA status join & database restore
        recent = self.db.recent_purchases(5)
        self.assertEqual(recent[0]["qa_status"], "PASS")
        self.db.add_item("Temp Item After Backup", "Kids", "Summer", 200, 400, opening_stock=1)
        self.assertEqual(len(self.db.search_items()), 2)
        self.db.restore_backup(bkp_path, username="admin")
        self.assertEqual(len(self.db.search_items()), 1)


if __name__ == "__main__":
    unittest.main()
