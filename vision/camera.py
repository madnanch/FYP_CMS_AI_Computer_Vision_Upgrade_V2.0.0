# FILE: vision/camera.py
"""
Non-blocking threaded OpenCV webcam capture + Tkinter CameraDialog.

Supports:
- Smooth ~25 FPS live preview in Tkinter via daemon capture thread + `after()`
- Optional live YOLOv8 bounding-box + FPS/latency HUD overlay
- Graceful "Upload Image from Disk" fallback when no webcam or OpenCV is present
"""
import threading
import time
import tkinter as tk
from tkinter import filedialog, messagebox
from PIL import Image, ImageTk

from config import T, COLOR_ACCENT, COLOR_SUCCESS, COLOR_DANGER, COLOR_WHITE, FONT_FAMILY, FONT_BOLD, FONT_SMALL
from components import ModernButton, center_dialog
from logger import get_logger

log = get_logger("vision.camera")


class CameraStream:
    """Thread-safe OpenCV webcam reader so Tkinter UI never freezes."""

    def __init__(self, device_index=0):
        self.device_index = device_index
        self._cap = None
        self._lock = threading.Lock()
        self._frame = None
        self._running = False
        self._thread = None
        self.fps = 0.0

    def start(self):
        try:
            import cv2
        except ImportError:
            return False, "OpenCV (opencv-python) is not installed. Use 'Upload Image' instead."

        cap = cv2.VideoCapture(self.device_index)
        if not cap or not cap.isOpened():
            if cap:
                cap.release()
            return False, "No webcam detected. Use 'Upload Image' to test offline."

        self._cap = cap
        self._running = True
        self._thread = threading.Thread(target=self._loop, daemon=True)
        self._thread.start()
        return True, "Webcam active"

    def _loop(self):
        import cv2

        last = time.perf_counter()
        while self._running and self._cap is not None:
            ok, bgr = self._cap.read()
            if not ok:
                time.sleep(0.03)
                continue
            rgb = cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)
            now = time.perf_counter()
            dt = max(1e-6, now - last)
            last = now
            with self._lock:
                self._frame = Image.fromarray(rgb)
                self.fps = 0.8 * self.fps + 0.2 * (1.0 / dt)
            time.sleep(0.01)

    def read(self):
        with self._lock:
            return self._frame.copy() if self._frame is not None else None

    def stop(self):
        self._running = False
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=0.5)
        if self._cap is not None:
            try:
                self._cap.release()
            except Exception:
                pass
            self._cap = None


def capture_or_upload_image(parent, title="Capture or Upload Garment Photo", live_detector=None):
    """
    Opens a themed modal allowing the user to either:
    1) Capture a frame from the live webcam (with optional YOLOv8 live overlay), or
    2) Upload an image file (JPG/PNG/BMP/WEBP) from disk.

    Returns a PIL.Image (RGB) or None if cancelled.
    """
    result = {"image": None}
    dlg = tk.Toplevel(parent)
    dlg.title(title)
    dlg.configure(bg=T["surface"])
    dlg.transient(parent.winfo_toplevel())
    dlg.grab_set()

    tk.Label(dlg, text=title, font=(FONT_FAMILY, 14, "bold"),
             bg=T["surface"], fg=T["text"]).pack(pady=(14, 4))
    status_lbl = tk.Label(dlg, text="Initializing camera...", font=FONT_SMALL,
                          bg=T["surface"], fg=T["text_sec"])
    status_lbl.pack(pady=(0, 8))

    preview_frame = tk.Frame(dlg, bg=T["surface_alt"], width=520, height=340,
                             highlightthickness=1, highlightbackground=T["border"])
    preview_frame.pack(padx=18, pady=4)
    preview_frame.pack_propagate(False)
    preview_lbl = tk.Label(preview_frame, text="No camera preview\nClick 'Upload Image from Disk' below",
                           bg=T["surface_alt"], fg=T["text_sec"], font=FONT_BOLD)
    preview_lbl.pack(fill="both", expand=True)

    stream = CameraStream()
    cam_ok, cam_msg = stream.start()
    status_lbl.config(text=cam_msg)
    state = {"photo": None, "after_id": None, "frame_count": 0, "last_det": None}

    def close_dialog():
        if state["after_id"]:
            try:
                dlg.after_cancel(state["after_id"])
            except Exception:
                pass
        stream.stop()
        dlg.destroy()

    def refresh_preview():
        if not dlg.winfo_exists():
            return
        frame = stream.read()
        if frame is not None:
            disp = frame
            state["frame_count"] += 1
            if live_detector is not None and state["frame_count"] % 4 == 1:
                try:
                    det_out = live_detector.detect_garments(frame)
                    state["last_det"] = det_out
                except Exception:
                    state["last_det"] = None
            if state["last_det"] and state["last_det"].get("detections"):
                disp = live_detector.draw_boxes(frame, state["last_det"]["detections"], color="#10b981")
                status_lbl.config(
                    text="Live {} | Cam {:.1f} FPS | Inf {} ms | {} object(s)".format(
                        state["last_det"]["backend"], stream.fps,
                        state["last_det"]["latency_ms"], len(state["last_det"]["detections"])
                    )
                )
            else:
                status_lbl.config(text="Live Webcam | {:.1f} FPS".format(stream.fps))
            disp = disp.copy()
            disp.thumbnail((512, 332), Image.BILINEAR)
            tk_img = ImageTk.PhotoImage(disp)
            state["photo"] = tk_img
            preview_lbl.config(image=tk_img, text="")
        state["after_id"] = dlg.after(40, refresh_preview)

    if cam_ok:
        refresh_preview()

    def do_capture():
        frame = stream.read()
        if frame is None:
            return messagebox.showwarning("No Frame", "Webcam frame not ready. Use 'Upload Image' instead.", parent=dlg)
        result["image"] = frame
        close_dialog()

    def do_upload():
        path = filedialog.askopenfilename(
            parent=dlg,
            title="Select Garment Image",
            filetypes=[("Image Files", "*.jpg *.jpeg *.png *.bmp *.webp"), ("All Files", "*.*")],
        )
        if not path:
            return
        try:
            result["image"] = Image.open(path).convert("RGB")
        except Exception as err:
            return messagebox.showerror("Invalid Image", "Could not open image:\n{}".format(err), parent=dlg)
        close_dialog()

    btn_row = tk.Frame(dlg, bg=T["surface"])
    btn_row.pack(fill="x", padx=18, pady=(12, 16))
    cap_btn = ModernButton(btn_row, text="📷 Capture Frame", bg=COLOR_SUCCESS, command=do_capture, pady=7)
    cap_btn.pack(side="left", fill="x", expand=True, padx=(0, 6))
    if not cam_ok:
        cap_btn.config(state="disabled")
    ModernButton(btn_row, text="📁 Upload Image from Disk", bg=COLOR_ACCENT, command=do_upload, pady=7).pack(
        side="left", fill="x", expand=True, padx=(0, 6))
    ModernButton(btn_row, text="Cancel", bg=COLOR_DANGER, command=close_dialog, pady=7).pack(side="left")

    dlg.protocol("WM_DELETE_WINDOW", close_dialog)
    center_dialog(dlg, parent.winfo_toplevel(), min_w=560, min_h=460)
    dlg.wait_window()
    return result["image"]
