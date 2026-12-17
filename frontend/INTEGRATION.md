# Frontend integration

The shell starts in `frontend/__main__.py`. `Controller` exposes Qt properties, slots and signals to QML. The repository's standalone OpenCV `app.py` opens hardware at import time, so the Qt app uses a separate worker adapter that reads the existing model and feature extraction code. Its 8-of-10 consensus is the repository baseline, with the IDLE class withheld. The letter panel describes output as a candidate.

## Media and catalog

See the [avatar authoring guide](avatar/README.md) for offline extraction, rig editing, transparent PNG export, development preview, and review.

Teaching clips live under `frontend/assets/` and resolve through `frontend/assets/teaching.json`. Keys match IDs in `catalog.json` or `letter-a` through `letter-z`. The alphabet lessons play [unreviewed prototype demonstrations](avatar/ALPHABET_PILOTS.md#install-or-replace-alphabet-demonstrations), including source-timed motion for J and Z. M and N show a QC warning.

The alphabet clips are articulated reconstructions of SignAlphaSet V3 recordings by Bindu Garg, Manisha Kasar, Achyut Kashyap, Amber Vats, Gunjan Sharma and Aditya Hange. Each teaching entry records its original archive member and source frame. [SignAlphaSet V3](https://doi.org/10.17632/8fmvr9m98w.3) · [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)

```json
{
  "hello": {
    "reviewed": true,
    "asset": {"type": "frames", "path": "hello", "fps": 24},
    "instructions": ["A reviewed instruction supplied by the content team."],
    "practiceReference": "hello-reference-v1",
    "source": "Content team reference ID",
    "permission": "Permission record ID"
  }
}
```

Frame files use zero-padded names such as `frame_0001.png` so alphabetical ordering preserves time. Export at a consistent size and frame rate. Use `{"type":"video","path":"hello.mp4"}` for local video. Test each intended codec and alpha rendering in the deployment environment. Keep source, permission and review evidence with the clips. Scene animation, frame playback and letter sequencing stay in QML. Fingerspelling requires a reviewed clip for every letter in the requested name or word.

The local JSON catalog currently supplies phrase discovery and normalized exact lookup. A future retrieval adapter can supply stable IDs, English titles, categories, aliases or approved templates, meaningful descriptions, and media references from the team's SQLite/FTS5 service. Resolve only approved mappings for Show a Sign. Return unsupported, unavailable and error states distinctly.

## Provisional service ports

| Capability | Connection point and expected data |
| --- | --- |
| Camera and inference | Qt Multimedia owns the selected default camera and view. An optional `Controller(frame_factories=...)` maps `letters`, `words` and `practice` to factories accepting a target reference string. The worker runs each factory, `process(QImage, timestamp_us)`, `finish()`, and `close()` on a QThread. A bounded single in-flight frame keeps latency and memory bounded. Windows camera images arrive unmirrored at the port; the baseline adapter flips its input to match the existing recognizer. Agree sampling guarantees before using the port for a temporal model. |
| Individual letters | Return `{"state":"…", "letter":"A"}` for a stable candidate. An empty letter means no stable candidate. Dynamic J/Z and rejection policies belong in a replacement service. |
| Fingerspelling | Return `{"state":"…", "committed":"…", "partial":"…", "suggestions":["…"]}`. Committed text is an append-only snapshot within a camera session. Partial text can change. Suggestions are alternatives to the newly committed text. UI acceptance adds it to the user's draft. |
| Practice assessment | Provide a reviewed `practiceReference`. `finish()` can return `{"summary":"…", "valid":true, "items":[{"aspect":"…", "guidance":"…"}]}`, an optional agreed `rating`, or `{"error":"…"}`. Mark attempts valid only when tracking supports the result. Valid attempts are recorded with their lesson ID. |
| Adaptive revision | Inject a service exposing `for_account(account_id)`. The returned account-scoped scheduler implements `due() -> list[str]` and `record(lesson_id, feedback)`. These callbacks should be fast local operations or read precomputed results because the UI calls them on the GUI thread. |
| Offline speech | Inject a microphone service with `start()`, `stop()`, `active`, `error`, and Qt signals `changed` and `transcript(str)`. Start and stop must return promptly while capture and STT run off-thread. Qt Text to Speech uses an installed offline Windows voice for messages and isolated letters. |
| Storage | The frontend stores saved IDs, history, valid assessment results and preferences under a Signroom account in the local SQLite file. No audio or camera frames are persisted. Remembered credentials use current-user Windows DPAPI. Keep stable IDs when replacing the catalog and agree on schema ownership before merging databases. |

Worker services should bound finish and cleanup time, return plain JSON-compatible values, and avoid touching QML objects. Session IDs discard stale callbacks when users navigate. Preview is available independently of unfinished assessment and word services.

## Verification

Run `.\venv\Scripts\python.exe -m frontend.tests.verify_ui` from the repository root. The harness uses a temporary SQLite profile and creates media-only test fixtures outside the shipping catalog. It writes screenshots under `frontend/screenshots`. For manual testing, use an actual reviewed clip and a signer, and verify dynamic recognition, instructional feedback, and scheduling only when those services are connected.

Qt references for the selected media APIs. [Qt 6.8 MediaPlayer](https://doc.qt.io/qt-6.8/qml-qtmultimedia-mediaplayer.html) · [Qt for Python 6.8 QTextToSpeech](https://doc.qt.io/qtforpython-6.8/PySide6/QtTextToSpeech/QTextToSpeech.html)
