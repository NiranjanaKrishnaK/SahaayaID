import numpy as np
import pytest

from sahaaya.database import Database
from sahaaya.security import encrypt_embedding, decrypt_embedding
from sahaaya.enrollment import save_enrollment


def test_database_enrollment_and_delete(tmp_path):
    db=Database(tmp_path/"db.sqlite3"); key=b"x"*32
    vectors=[np.ones(512,dtype=np.float32)*i for i in range(1,4)]
    save_enrollment(db,key,"C1","A Customer","",vectors)
    assert len(db.customers())==1 and len(db.embeddings())==3
    blob=db.embeddings()[0]["embedding"]
    assert not blob.endswith(vectors[0].tobytes())
    db.delete_customer("C1")
    assert not db.customers() and not db.embeddings()


def test_authenticated_encryption():
    key=b"k"*32; payload=b"private vector"
    cipher=encrypt_embedding(payload,key)
    assert decrypt_embedding(cipher,key)==payload
    with pytest.raises(Exception): decrypt_embedding(cipher,key[:-1]+b"z")

