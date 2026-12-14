"""Load encrypted gallery and perform thresholded cosine matching."""
import numpy as np
from .security import decrypt_embedding


def load_gallery(db, key):
    gallery={}
    for row in db.embeddings():
        raw=decrypt_embedding(row["embedding"],key)
        vec=np.frombuffer(raw,dtype=np.float32)
        if vec.shape != (512,): raise ValueError("A stored biometric has an invalid dimension.")
        gallery.setdefault(row["customer_id"],[]).append(vec.copy())
    return gallery

