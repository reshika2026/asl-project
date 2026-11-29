import cv2, mediapipe as mp, csv
from features import extract_features

mp_hands = mp.solutions.hands
draw = mp.solutions.drawing_utils
hands = mp_hands.Hands(max_num_hands=1, min_detection_confidence=0.7)
cap = cv2.VideoCapture(0)
FILE = "data/static.csv"
counts = {}

while True:
    ok, frame = cap.read()
    if not ok: break
    frame = cv2.flip(frame, 1)
    res = hands.process(cv2.cvtColor(frame, cv2.COLOR_BGR2RGB))
    key = cv2.waitKey(1) & 0xFF
    if key == 27: break
    if res.multi_hand_landmarks:
        hl = res.multi_hand_landmarks[0]
        draw.draw_landmarks(frame, hl, mp_hands.HAND_CONNECTIONS)
        if (ord('a') <= key <= ord('z')) or key == ord('1'):
            label = "IDLE" if key == ord('1') else chr(key).upper()
            with open(FILE, "a", newline="") as f:
                csv.writer(f).writerow([label, *extract_features(hl)])
            counts[label] = counts.get(label, 0) + 1
    cv2.putText(frame, str(counts), (10, 30), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 255, 0), 1)
    cv2.imshow("collect", frame)

cap.release(); cv2.destroyAllWindows()