import numpy as np

def extract_features(hand_landmarks):
    pts = np.array([[p.x, p.y, p.z] for p in hand_landmarks.landmark])
    pts -= pts[0]
    scale = np.max(np.linalg.norm(pts, axis=1))
    pts /= (scale if scale > 0 else 1)
    return pts.flatten()