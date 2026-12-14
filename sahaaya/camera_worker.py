"""Responsive OpenCV camera worker for PySide6."""
import cv2
from threading import Event
from PySide6.QtCore import QThread, Signal


class CameraWorker(QThread):
    frame_ready = Signal(object)
    error = Signal(str)
    camera_ready = Signal()
    processing_error = Signal(str)

    def __init__(self, camera_index=0, process_frame=None, parent=None):
        super().__init__(parent); self.camera_index=camera_index; self.process_frame=process_frame; self._running=True
        self._resume_event=Event(); self._resume_event.set()

    def run(self):
        cap=None
        try:
            try:
                cap=cv2.VideoCapture(self.camera_index, cv2.CAP_DSHOW)
                if not cap.isOpened():
                    cap.release()
                    cap=cv2.VideoCapture(self.camera_index, cv2.CAP_ANY)
            except cv2.error as exc:
                self.error.emit(f"Windows could not initialize the camera. Check camera privacy permission and close other camera apps. Details: {exc}")
                return
            if cap is None or not cap.isOpened():
                self.error.emit("Camera unavailable. Check Windows camera permission, connection, and whether another app is using it.")
                return
            cap.set(cv2.CAP_PROP_FRAME_WIDTH, 800); cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 600)
            self.camera_ready.emit()
            while self._running:
                if not self._resume_event.wait(0.1): continue
                try: ok, frame=cap.read()
                except cv2.error as exc:
                    self.error.emit(f"Camera read failed. Check privacy permission or reconnect the camera. Details: {exc}"); break
                if not ok or frame is None:
                    self.error.emit("Camera stopped providing frames. Check camera permission and connection."); break
                frame=cv2.flip(frame,1)
                if self.process_frame:
                    try: frame=self.process_frame(frame)
                    except Exception as exc: self.processing_error.emit(str(exc)); break
                self.frame_ready.emit(frame); self.msleep(25)
        finally:
            if cap is not None: cap.release()

    def pause(self): self._resume_event.clear()
    def resume(self): self._resume_event.set()
    def stop(self): self._running=False; self._resume_event.set(); self.wait(3000)

