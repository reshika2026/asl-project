import cv2, mediapipe as mp, csv, glob, random
from features import extract_features

ROOT = "data/asl_alphabet_train/asl_alphabet_train"
LIMIT = 300
random.seed(42)
hands = mp.solutions.hands.Hands(static_image_mode=True, max_num_hands=1,
                                 min_detection_confidence=0.5)

with open("data/static.csv", "a", newline="") as f:
    w = csv.writer(f)
    for letter in "ABCDEFGHIKLMNOPQRSTUVWXY":
        files = glob.glob(f"{ROOT}/{letter}/*.jpg")
        files = random.sample(files, min(LIMIT, len(files)))
        n = 0
        for p in files:
            img = cv2.imread(p)
            if img is None: continue
            img = cv2.flip(img, 1)
            res = hands.process(cv2.cvtColor(img, cv2.COLOR_BGR2RGB))
            if res.multi_hand_landmarks:
                w.writerow([letter, *extract_features(res.multi_hand_landmarks[0])])
                n += 1
        print(letter, n)