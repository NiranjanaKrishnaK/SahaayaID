import numpy as np
from sahaaya.face_engine import FaceEngine
from sahaaya.recognition import load_gallery
from sahaaya.database import Database
from sahaaya.security import encrypt_embedding


def test_cosine_and_unknown():
    a=np.ones(512,dtype=np.float32)
    assert FaceEngine.cosine(a,a)>0.999
    engine=FaceEngine.__new__(FaceEngine)
    match,score=engine.identify(a,{"known":[-a]},threshold=0.72)
    assert match is None and score < 0.72
    match,_=engine.identify(a,{"known":[a]},threshold=0.72)
    assert match=="known"


def test_gallery_decrypt(tmp_path):
    db=Database(tmp_path/"db.sqlite3"); key=b"a"*32
    db.add_customer("K","Name","",[encrypt_embedding(np.ones(512,dtype=np.float32).tobytes(),key)])
    assert load_gallery(db,key)["K"][0].shape==(512,)

