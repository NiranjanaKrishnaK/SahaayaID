"""Basic interactive Face Mesh challenge. This is not certified anti-spoofing."""
import random
import time
import cv2
import mediapipe as mp


class LivenessChallenge:
    def __init__(self, timeout=20, tracker=None):
        self.timeout = timeout
        self.challenge = random.choice(("BLINK BOTH EYES", "TURN HEAD LEFT", "TURN HEAD RIGHT"))
        self.started = time.monotonic()
        self.tracker = tracker or FaceMeshTracker()
        self.owns_tracker = tracker is None
        self.baseline = None
        self.blink_seen = False

    def process(self, bgr):
        return self.process_landmarks(self.tracker.process(bgr))

    def process_landmarks(self, landmarks):
        if time.monotonic() - self.started > self.timeout: return False, "CHALLENGE TIMED OUT"
        if landmarks is None: return False, "CENTER YOUR FACE IN THE CAMERA"
        p = landmarks
        yaw = (p[1][0] - p[234][0]) / max(0.001, p[454][0] - p[234][0])
        left_eye = abs(p[159][1]-p[145][1]); right_eye = abs(p[386][1]-p[374][1])
        ratio = (left_eye + right_eye) / 2
        if self.baseline is None: self.baseline = (yaw, ratio)
        if self.challenge == "BLINK BOTH EYES":
            self.blink_seen |= ratio < self.baseline[1] * 0.60
            passed = self.blink_seen and ratio > self.baseline[1] * 0.80
        elif self.challenge.endswith("LEFT"): passed = yaw < self.baseline[0] - 0.045
        else: passed = yaw > self.baseline[0] + 0.045
        return (True, "LIVENESS PASSED") if passed else (False, self.challenge)

    def close(self):
        if self.owns_tracker: self.tracker.close()


class FaceMeshTracker:
    """One persistent MediaPipe Face Mesh tracker shared by preview and liveness."""
    def __init__(self):
        self.mesh = mp.solutions.face_mesh.FaceMesh(static_image_mode=False, max_num_faces=1,
                    refine_landmarks=True, min_detection_confidence=0.5, min_tracking_confidence=0.5)
        self.last_landmarks = None

    def process(self, bgr):
        result = self.mesh.process(cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB))
        if not result.multi_face_landmarks:
            self.last_landmarks = None
            return None
        self.last_landmarks = [(p.x, p.y, p.z) for p in result.multi_face_landmarks[0].landmark]
        return self.last_landmarks

    @staticmethod
    def draw(frame, landmarks):
        if landmarks is None: return frame
        h,w=frame.shape[:2]
        points=[(int(x*w),int(y*h)) for x,y,_ in landmarks]
        for a,b in mp.solutions.face_mesh.FACEMESH_TESSELATION:
            cv2.line(frame,points[a],points[b],(45,205,130),1,cv2.LINE_AA)
        for a,b in mp.solutions.face_mesh.FACEMESH_CONTOURS | mp.solutions.face_mesh.FACEMESH_IRISES:
            cv2.line(frame,points[a],points[b],(255,255,0),2,cv2.LINE_AA)
        for x,y in points:
            cv2.circle(frame,(x,y),1,(80,255,181),-1,cv2.LINE_AA)
        return frame

    def close(self):
        self.mesh.close()

