# SignaLingua

**A Windows desktop studio for learning American Sign Language and trying live sign recognition.**

What does “thank you” look like in ASL? Start there. Open a lesson, replay the demonstration when a clip is available, and save it for later. Then turn on your webcam, hold an ASL letter, and see what the model reads on screen.

[Quick start](#quick-start) · [Try it in two minutes](#try-it-in-two-minutes) · [How recognition works](#how-recognition-works) · [Train the baseline](#train-the-baseline)

![SignaLingua's Learn screen with everyday expressions, alphabet lessons, and a searchable library](frontend/screenshots/signalingua/09-signalingua-discover-refined.png)

## A place to start with ASL

Sometimes you come to a language app with one thing you want to say. SignaLingua opens to **Learn**, where you can look up an everyday expression or explore the alphabet at your own pace. Saved lessons and history give you a way back to the signs you've already found.

The project also gives you a way to see what a computer picks up when you sign. The recognition tools range from isolated letters to fingerspelling and a small set of individual words. A result is shown as a **candidate** so you can compare it with what you intended to sign.

For a closer look at the computer vision, the repository also includes a standalone OpenCV demo. It draws the hand landmarks directly on the webcam feed, so you can see what the classifier has to work with.

## Inside the desktop app

| Open this | What you can do |
| --- | --- |
| **Learn** | Browse everyday expressions, alphabet lessons, and learning pathways. Open a lesson, play its demonstration when available, and find it again under **Saved** or **History**. |
| **Show a Sign** | Enter an English expression and look for a match in the local catalog. If there's no exact match, explore suggested entries. Fingerspelling a name requires a reviewed clip for each letter. |
| **Letter Recognition** | Turn on the webcam and sign one letter at a time. Read the current candidate or use **Speak letter** when a system voice is available. |
| **Word Mode** | Try camera-based fingerspelling, review suggestions, and edit the message before speaking it. You can also type a message directly. |
| **Word Translator** | Try recognizing individual signs from a small experimental vocabulary, including **Hello**, **Help**, **Thanks**, **Yes**, and **No**. |

SignaLingua uses a local account to keep track of saved lessons, history, and preferences. The catalog and bundled recognition models run locally. Speech output uses an installed system voice. Microphone dictation requires a separate local Vosk model.

## Quick start

Use **Windows and Python 3.11**. You'll need a webcam for live recognition. Run the PowerShell commands from the repository root.

### Launch SignaLingua

```powershell
git clone https://github.com/reshika2026/asl-project.git
cd asl-project
py -3.11 -m venv venv
.\venv\Scripts\python.exe -m pip install -r requirements.txt -r frontend/requirements.txt
.\venv\Scripts\python.exe -m frontend
```

If you already have the repository and a Python 3.11 virtual environment, start with the dependency install. On first launch, create a local account from **Welcome**. Select **Remember me on this device** if you'd like to go straight to Learn on future launches.

The full install above includes the desktop and recognition dependencies. To explore the library and interface without the recognition stack, install just `frontend/requirements.txt` in a Python 3.11 environment. The [desktop walkthrough](frontend/README.md) covers both the launch and account behavior in more detail.

### Run the standalone webcam demo

Using the same environment, run:

```powershell
.\venv\Scripts\python.exe app.py
```

If you only want the webcam demo, install `requirements.txt`. It loads the bundled [Random Forest model](models/static.pkl), so you can try it immediately after installing dependencies. Press **Esc** in the camera window to close it.

## Try it in two minutes

1. In **Learn**, search for **Thank you**. Open the lesson, save it, then return to the library and find it under **Saved**.
2. Open the **Alphabet** tab and choose a letter. If the lesson has a demonstration, replay it and look at the fingers and palm before trying the shape yourself.
3. Open **Letter Recognition**, start the camera, and try a static letter such as **A** or **B**. Keep your hand in frame and hold it steady for a moment. Compare the candidate on screen with the letter you signed.
4. Open **Word Mode**, type a short message, and choose **Speak** if your system has a voice installed. With a webcam and the recognition backend available, try fingerspelling and compare the result with the message you intended.

If the camera stays blank, check that Windows allows desktop apps to use it and close other apps that may be using the webcam. If the camera works but the prediction keeps changing, try better lighting, keep your whole hand visible, and leave a brief pause between letters.

## How recognition works

### From a webcam frame to a letter

The standalone demo shows the recognition pipeline in its simplest form:

```text
Webcam frame
    → MediaPipe detects 21 hand landmarks
    → Wrist-relative coordinates become 63 normalized features
    → A Random Forest predicts a label for the frame
    → Agreement across frames determines what appears on screen
```

[Feature extraction](features.py) puts the wrist at the origin and scales the landmark coordinates by the farthest point from the wrist. This makes the input less sensitive to where the hand is in the frame and how large it appears. Each of the 21 landmarks contributes three coordinates.

A single frame can capture your hand halfway between two shapes. The demo waits for the same label in **at least 8 of the last 10 predictions** before displaying it. It clears that history when the hand leaves the frame and keeps the neutral `IDLE` class out of the display. The bundled baseline covers **24 static letters**, A–I and K–Y. **J** and **Z** depend on motion and use a temporal model in the desktop backend.

### Where the desktop backend goes further

The PySide6/QML app uses the available local model files to connect several recognition tools. A static neural classifier handles handshapes, while temporal models look at sequences of landmarks for moving letters and isolated word signs. Word Mode assembles fingerspelling into editable text. If the desktop backend is unavailable and the baseline dependencies are installed, Letter Recognition can fall back to the Random Forest.

The **8-of-10** rule describes the Random Forest baseline. The newer desktop recognizers use their own stabilization logic. See the [desktop integration guide](frontend/INTEGRATION.md) for how camera frames and results move between the interface and recognition services.

## What the results mean

Live predictions can vary with lighting, camera angle, hand visibility, signing speed, and how closely a sign resembles the training examples. The [evaluation report](models/EVALUATION_REPORT.md) records results for specific model test sets, including tests on random hand poses and a small dynamic-letter test set. Live webcam performance depends on the conditions and the signer.

**Show a Sign** looks up expressions in a local catalog. **Word Translator** recognizes isolated signs from its trained vocabulary. The project focuses on these bounded tasks and on fingerspelling, with continuous ASL conversation outside its current scope.

Some lessons have no clip yet. The bundled alphabet animations are prototype demonstrations, and assessed practice requires a reviewed lesson reference and a connected assessment service.

## Train the baseline

The repository includes [the landmark dataset](data/static.csv) and the trained model used by `app.py`. The training script uses a stratified 80/20 split, fits a 200-tree Random Forest, and prints accuracy, per-class metrics, and a confusion matrix.

```powershell
.\venv\Scripts\python.exe train_static.py
```

Training writes the new model to `models/static.pkl`, replacing the existing file. The other training paths are under [`src/models/`](src/models/).

| If you want to… | Start here |
| --- | --- |
| Capture your own samples | Run [`collect_static.py`](collect_static.py). In the camera window, press a letter key to save a labeled sample or **1** to save a neutral pose. Press **Esc** to finish. |
| Extract landmarks from ASL Alphabet images | [`convert_dataset.py`](convert_dataset.py) reads a separately downloaded Kaggle dataset from `data/asl_alphabet_train/asl_alphabet_train`. |
| Inspect the newer models | Browse the [training and inference code](src/models/) and the [evaluation report](models/EVALUATION_REPORT.md). |

Both data collection scripts append to `data/static.csv`. Keep a copy of the original CSV if you want to compare results before and after collecting more samples.

## Find your way around the code

| Where | What lives there |
| --- | --- |
| [`frontend/`](frontend/) | Windows desktop app, QML screens, local accounts, lesson catalog, and teaching assets |
| [`app.py`](app.py) | Standalone OpenCV recognizer with the webcam overlay |
| [`features.py`](features.py) and [`train_static.py`](train_static.py) | Baseline feature extraction and Random Forest training |
| [`src/`](src/) | Hand tracking, neural models, fingerspelling, speech, and desktop integration adapters |
| [`models/`](models/) | Bundled model files and evaluation outputs |
| [`tests/`](tests/) | Automated tests for the recognition and backend code |

The [avatar authoring guide](frontend/avatar/README.md) covers how teaching previews are generated and reviewed. The [frontend guide](frontend/README.md) has a longer walkthrough of the desktop interface.

## Data and credits

- **Alphabet demonstrations** draw on **SignAlphaSet V3** recordings by Bindu Garg, Manisha Kasar, Achyut Kashyap, Amber Vats, and Aditya Hange. The source dataset is licensed under CC BY 4.0. Individual source and review records are documented in the [teaching manifest](frontend/assets/teaching.json). [SignAlphaSet V3](https://doi.org/10.17632/8fmvr9m98w.3) · [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)
- **Baseline training** uses landmark rows in `data/static.csv`. The [dataset converter](convert_dataset.py) supports images from Kaggle's ASL Alphabet dataset, and the [webcam collector](collect_static.py) captures additional labeled poses.
- **Technologies** include Python, PySide6 and QML for the interface, OpenCV and MediaPipe for webcam processing, scikit-learn and PyTorch for the models, and SQLite for local app data.
