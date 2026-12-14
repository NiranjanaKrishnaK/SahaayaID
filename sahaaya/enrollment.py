"""Enrollment validation and encrypted embedding persistence."""
import numpy as np
from .security import encrypt_embedding


def save_enrollment(db, key, customer_id, name, notes, embeddings):
    if not customer_id.strip() or not name.strip(): raise ValueError("Customer ID and full name are required.")
    if len(embeddings) < 3: raise ValueError("Capture at least three usable face samples.")
    if any(np.asarray(e).shape != (512,) or not np.isfinite(e).all() for e in embeddings):
        raise ValueError("A face sample was invalid. Please capture again.")
    encrypted=[encrypt_embedding(np.asarray(e,dtype=np.float32).tobytes(),key) for e in embeddings]
    db.add_customer(customer_id.strip(),name.strip(),notes.strip(),encrypted)

