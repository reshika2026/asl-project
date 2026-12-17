# ASL Recognition Project

Real-time ASL static letter recognition using MediaPipe hand landmarks and a Random Forest classifier.

The native SignaLingua desktop interface is available through `python -m frontend`.
See the [frontend setup and walkthrough](frontend/README.md).

## Setup (Windows, Python 3.11)

1. Create and activate a virtual environment:
   ```powershell
   py -3.11 -m venv venv
   .\venv\Scripts\Activate.ps1
   ```

2. Install dependencies:
   ```powershell
   pip install -r requirements.txt
   ```

3. Run the live recognizer:
   ```powershell
   python app.py
   ```
   Press `Esc` to quit.

## Files
- `app.py` — Live webcam recognition
- `features.py` — Extracts 63 normalized hand landmark features
- `train_static.py` — Trains the Random Forest model from `data/static.csv`
- `collect_static.py` — Record additional webcam samples
- `convert_dataset.py` — Converts the Kaggle ASL Alphabet images to `data/static.csv` (requires downloading the dataset separately)
