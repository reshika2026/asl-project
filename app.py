import cv2
import mediapipe as mp
import joblib
import numpy as np
from collections import deque
from features import extract_features

# 1. Load trained static model
clf = joblib.load("models/static.pkl")

# 2. Setup MediaPipe
mp_hands = mp.solutions.hands
draw = mp.solutions.drawing_utils
hands = mp_hands.Hands(max_num_hands=1, min_detection_confidence=0.7, min_tracking_confidence=0.7)

# 3. Setup Webcam
cap = cv2.VideoCapture(0)

# Window buffer for smoothing (last 10 predictions)
history = deque(maxlen=10)
current_letter = ""

print("Starting live recognition. Press 'Esc' to exit.")

while True:
    ok, frame = cap.read()
    if not ok:
        break

    frame = cv2.flip(frame, 1)
    h, w, _ = frame.shape
    rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
    res = hands.process(rgb)

    display_char = ""

    if res.multi_hand_landmarks:
        hl = res.multi_hand_landmarks[0]
        draw.draw_landmarks(frame, hl, mp_hands.HAND_CONNECTIONS)
        
        # Extract features (63 values)
        feat = extract_features(hl).reshape(1, -1)
        
        # Predict sign
        pred = clf.predict(feat)[0]
        history.append(pred)

        # Smooth prediction: only trigger if the majority of the last 10 frames agree
        if len(history) == 10:
            most_common = max(set(history), key=history.count)
            if history.count(most_common) >= 8:  # 80% consensus
                display_char = most_common
    else:
        history.clear()

    # If predicted IDLE or empty, display nothing / neutral
    text_to_show = "" if display_char == "IDLE" else display_char

    # Overlay UI
    cv2.rectangle(frame, (0, 0), (w, 80), (0, 0, 0), -1)
    cv2.putText(frame, f"Sign: {text_to_show}", (20, 55),
                cv2.FONT_HERSHEY_SIMPLEX, 1.5, (0, 255, 0), 3)

    cv2.imshow("ASL Recognition", frame)
    key = cv2.waitKey(1) & 0xFF
    if key == 27:  # Esc key
        break

cap.release()
cv2.destroyAllWindows()
