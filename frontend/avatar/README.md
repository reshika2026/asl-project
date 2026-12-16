# Signroom avatar authoring

The same articulated mannequin is used for all poses. `appearance.py` contains the SVG head, neck and torso and the matte-grey palette. `rig.py` defines fixed bone lengths, palm quaternion orientation, editable joint directions and angular limits. `render.py` projects the rig onto transparent 2D QImages and paints shaded silhouettes, creases and nails. It retains depth through projection for foreshortening and ordering. Motion JSON and exported media are separate from those sources.

[Articulation inspection sheet](previews/inspection.png) · [Transparent neutral render](previews/neutral.png) · [Signroom lesson player](previews/signroom-player.png)

Open the included editable technical sequence directly with `.\venv\Scripts\python.exe -m frontend.avatar preview frontend/avatar/previews/technical-motion.json`.

## Run from the repository root on Windows

Use the existing project venv with PySide6, NumPy, SciPy, OpenCV and MediaPipe Holistic Solutions. Verified with PySide6 6.8.3, OpenCV 4.11 and MediaPipe 0.10.21. The player consumes PNGs and can run without the authoring dependencies.

Generate and inspect the technical motion. Use new output paths for JSON, NPZ and frame directories.

```powershell
New-Item -ItemType Directory -Force .\avatar-work | Out-Null
.\venv\Scripts\python.exe -m frontend.avatar technical .\avatar-work\technical.json
.\venv\Scripts\python.exe -m frontend.avatar export .\avatar-work\technical.json .\avatar-work\technical-frames --id avatar-articulation --size 768 --fps 24
.\venv\Scripts\python.exe -m frontend.avatar preview .\avatar-work\technical-frames
.\venv\Scripts\python.exe -m frontend.avatar sheet .\avatar-work\inspection.png
.\venv\Scripts\python.exe -m frontend.avatar preview .\avatar-work\inspection.png
```

Process an authorized local recording. Replace the source and permission labels with your actual records.

```powershell
.\venv\Scripts\python.exe -m frontend.avatar extract .\avatar-work\reference.mp4 .\avatar-work\reference.npz --source "Signer session A, take 03" --permission "Consent record A-03"
.\venv\Scripts\python.exe -m frontend.avatar retarget .\avatar-work\reference.npz .\avatar-work\reference-poses.json
.\venv\Scripts\python.exe -m frontend.avatar preview .\avatar-work\reference-poses.json
.\venv\Scripts\python.exe -m frontend.avatar export .\avatar-work\reference-poses.json .\avatar-work\hello --id hello --size 768 --fps 24
```

Capture a single signer facing the camera, with their face, shoulders, wrists and both hands visible. Pass `--mirrored` only for a recording already horizontally flipped. The extractor flips the pixels back before tracking. Holistic left and right are the signer's anatomical sides. The archive keeps normalized pose, hand and face coordinates, pose-world coordinates, point validity, available pose visibility, decoder timestamps and a SHA-256 source digest. It contains derived motion and provenance. Treat it according to the recording's permission terms. The CLI processes local files, with no reference downloader.

The retargeter scales image x/y by width/height and keeps estimated z through joint calculations. Hand and face z are local to their tracking crops. Arm depth comes from the body projection. Use `--allow-cfr-fallback` at extraction only when the source has a known constant frame rate and its decoder timestamps are unavailable. Avoid camera cuts and fast motion blur.

## Correct and review

Each JSON frame is either a pose or `null`, with zero-based frame notes in `warnings`. Edit `upper` and `lower` joint directions, `palm` (xyzw quaternion), `fingers` (thumb, index, middle, ring, little; three local segment vectors each), `layer` (positive brings a limb forward), root `shift`, body yaw/pitch/roll, or facial controls. `rig.digit_angles` in Python generates local vectors from spread and joint flexion. The editable JSON stores solutions after retargeting, so corrections need no repeated video processing.

Missing or collapsed hands, ambiguous wrist alignment, unusable shoulders, and absent facial tracks produce a gap. Interpolation uses adjacent compatible poses and fixed joint lengths. It does not bridge missing poses or timestamp gaps over 150 ms. Preview can render gaps as transparent frames. Strict export rejects them; `--allow-gaps` is for diagnosis and records their frame numbers in the manifest. Keep the technical fixture out of the teaching catalog.

The exporter writes `frame_0001.png` onward and `animation.json`, including source provenance, timing, warnings and a pending review status. After an appropriate reviewer confirms the clip against the authorized recording, copy its folder to `frontend/assets/<id>/`. Add an entry to `frontend/assets/teaching.json` keyed by the existing catalog ID and use `{"reviewed":true,"asset":{"type":"frames","path":"<id>","fps":24}}` with actual review and source records. The production catalog excludes pending-review and technical clips. For draft playback use the preview command. The developer integration test opts in to a flagged technical lesson in an isolated profile.

## Limits

Monocular hand and body depth cannot reliably reconstruct hidden fingers, exact palm rotation at edge-on angles, or physical contact. Fixed proportions can shift contact and land a wrist slightly away from its reference position. The renderer uses projected silhouettes and estimated painter order. A tightly crossed digit, an edge-on palm, or two interlocking hands can remain ambiguous even when the rig has depth. There is no collision or disocclusion solver. Use frame edits, an alternate authorized angle, or a reviewed signer video when the 2D clip does not show a distinction reliably. Eyelid, brow, head, and mouth controls approximate visible motion and require human review for ASL non-manual markers.

## Visual audit

- The first sheet exposed visible bands across elbows and wrists. Continuous arm silhouettes and a rounded wrist transition reduce the seams in the updated neutral and bent-arm renders.
- The full-body player view shows the overall trajectory, but side-on fingers and exact opposition are harder to distinguish at that scale. The inspection sheet includes enlarged side, opposition, crossed-digit, rotated-wrist and two-hand views.
- The technical lesson initially showed a practice button and a signing-instruction panel. Its development version now uses inspection copy, hides practice and saving, and labels the clip Non-ASL.

## Verify

```powershell
.\venv\Scripts\python.exe -m frontend.tests.verify_avatar frontend/avatar/previews/signroom-player.png
.\venv\Scripts\python.exe -m frontend.tests.verify_ui
```

The avatar tests use a generated blank recording with the real Holistic graph and a synthetic valid landmark fixture. The former checks decoding and missing detections. The latter checks retargeting, missing hands, and gap rejection. The native lesson test loads and plays the same transparent PNGs production uses, with an explicit development label. An authorized live-action ASL recording was not supplied for this implementation.
