import numpy as np
import mediapipe as mp

from sahaaya.liveness import FaceMeshTracker


def test_mesh_draw_maps_normalized_landmarks_to_frame_pixels():
    edge=next(iter(mp.solutions.face_mesh.FACEMESH_TESSELATION))
    points=[(0.1,0.1,0.0)]*478
    points[edge[0]]=(0.2,0.2,0.0)
    points[edge[1]]=(0.8,0.8,0.0)
    frame=np.zeros((100,100,3),dtype=np.uint8)
    FaceMeshTracker.draw(frame,points)
    assert frame[20,20].any()
    assert frame[80,80].any()
