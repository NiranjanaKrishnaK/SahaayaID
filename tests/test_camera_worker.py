import threading
import time

import numpy as np
from sahaaya.camera_worker import CameraWorker


class FakeCapture:
    def __init__(self): self.released=False
    def isOpened(self): return True
    def set(self,*args): return True
    def read(self): return True,np.zeros((24,32,3),dtype=np.uint8)
    def release(self): self.released=True


def test_camera_worker_pause_resume_stop(monkeypatch):
    capture=FakeCapture(); monkeypatch.setattr("sahaaya.camera_worker.cv2.VideoCapture",lambda *args:capture)
    frames=[]; lock=threading.Lock()
    def process(frame):
        with lock: frames.append(1)
        return frame
    worker=CameraWorker(process_frame=process)
    worker.start()
    deadline=time.monotonic()+2
    while time.monotonic()<deadline:
        with lock: count=len(frames)
        if count>=3: break
        time.sleep(0.01)
    assert count>=3
    worker.pause(); time.sleep(0.12)
    with lock: paused_count=len(frames)
    time.sleep(0.12)
    with lock: assert len(frames)==paused_count
    worker.resume(); time.sleep(0.08)
    worker.stop()
    assert not worker.isRunning()
    assert capture.released
