"""CPU only MTCNN alignment and pretrained FaceNet inference."""
import numpy as np
import torch
from facenet_pytorch import MTCNN, InceptionResnetV1
from pathlib import Path


class FaceEngine:
    def __init__(self, device="cpu", checkpoint=None):
        self.device = torch.device("cpu")
        torch.set_num_threads(max(1, min(4, torch.get_num_threads())))
        self.detector = MTCNN(image_size=160, margin=20, keep_all=True, device=self.device, post_process=True)
        candidates = [Path(checkpoint)] if checkpoint else []
        candidates += [Path(__file__).resolve().parents[1] / "models" / "checkpoints" / "facenet-vggface2.pt",
                       Path.home() / ".cache" / "torch" / "checkpoints" / "20180402-114759-vggface2.pt"]
        weight = next((p for p in candidates if p.is_file()), None)
        if weight is None:
            raise FileNotFoundError("FaceNet VGGFace2 checkpoint is missing. Place the pretrained 20180402-114759-vggface2.pt file in models/checkpoints/.")
        self.model = InceptionResnetV1(pretrained=None).eval().to(self.device)
        state = torch.load(weight, map_location=self.device, weights_only=True)
        # The distributed VGGFace2 checkpoint also contains its training classifier.
        # Embeddings use the shared backbone and do not include that classifier.
        state = {name: tensor for name, tensor in state.items() if not name.startswith("logits.")}
        self.model.load_state_dict(state)

    def embeddings_for_frame(self, bgr):
        crops, _, _ = self.detect_and_align(bgr)
        return self.embed_aligned(crops)

    def detect_and_align(self, bgr):
        """Return MTCNN aligned crops, face boxes, and detector scores for one frame."""
        from PIL import Image
        rgb = Image.fromarray(bgr[:, :, ::-1])
        boxes, probabilities = self.detector.detect(rgb)
        if boxes is None: return [], [], []
        boxes = [box for box, probability in zip(boxes, probabilities) if probability is not None]
        probabilities = [float(probability) for probability in probabilities if probability is not None]
        if not boxes: return [], [], []
        faces = self.detector.extract(rgb, np.asarray(boxes, dtype=np.float32), None)
        if faces.ndim == 3: faces = faces.unsqueeze(0)
        return [faces[i] for i in range(len(boxes))], boxes, probabilities

    def embed_aligned(self, aligned_faces):
        if not aligned_faces: return []
        faces = torch.stack(aligned_faces) if isinstance(aligned_faces, (list, tuple)) else aligned_faces
        with torch.inference_mode(): result = self.model(faces.to(self.device)).cpu().numpy()
        return [v.astype(np.float32) for v in result]

    @staticmethod
    def cosine(a, b):
        a, b = np.asarray(a, dtype=np.float32), np.asarray(b, dtype=np.float32)
        den = float(np.linalg.norm(a) * np.linalg.norm(b))
        return float(np.dot(a, b) / den) if den else -1.0

    def identify(self, live, enrolled, threshold=0.72):
        best_id, best = None, -1.0
        for cid, samples in enrolled.items():
            score = max((self.cosine(live, sample) for sample in samples), default=-1)
            if score > best: best_id, best = cid, score
        return (best_id if best >= threshold else None), best

