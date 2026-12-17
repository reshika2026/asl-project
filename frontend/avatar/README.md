# Signroom avatar authoring

The avatar is an original upper-body illustration driven by the Signroom rig. The matte charcoal shirt and warm-grey hands share a soft upper-left light. The hand surfaces follow the original articulated chains through curved, tapered cross-sections. Each visible surface contributes depth per pixel, including through a curl or across another finger. A continuous arm surface joins the wrist and a fitted sleeve follows the upper arm. The head and torso use vector artwork with editable facial controls and depth for occlusion.

- [Before and after](previews/comparison.png)
- [2048 × 2048 transparent neutral render](previews/neutral.png)
- [Hand inspection sheet](previews/inspection.png)
- [Non-ASL technical animation](previews/technical-animation.mp4) and [editable motion](previews/technical-motion.json)
- [Complete Windows development preview](previews/avatar-preview.png), [compact preview](previews/avatar-preview-compact.png), and [right-hand view](previews/avatar-preview-hand.png)
- [Signroom lesson playback](previews/signroom-player.png)

## Preview and export on Windows

From the repository root, use the project venv.

```powershell
.\venv\Scripts\python.exe -m frontend.avatar preview frontend/avatar/previews/technical-motion.json
```

Opening a motion file shows the preview window while one worker prepares the transparent frames. The window shows frame progress and the first rendered image. Playback controls become available when the sequence is ready. The most recent rendered motion up to 96 MiB is cached locally for reopening. Source edits and renderer changes invalidate that cache. Open an existing export directory to use its PNGs directly, as the Signroom lesson player does.

Use the test selector for the technical sequence, individual handshapes, the two-handed pose, and neutral pose. The selector beside it switches between full-avatar, left-hand and right-hand views. During motion playback the hand views follow the wrist within the rendered frame, including other parts of the avatar where they overlap. Individual hand tests render the selected hand in isolation. Earlier exports without the pose sidecar support full-avatar playback.

Use the timeline or Previous frame and Next frame to locate a pose. The displayed time is the exported frame time, starting at 0 seconds. The development preview includes a geometry review line and a neutral-pose reset. These controls are scoped to the standalone development window. The Signroom lesson and Show a Sign keep their shared learner transport. In the smallest windows, the fallback scrolls to reveal keyboard focus.

Generate new files for authoring work.

```powershell
New-Item -ItemType Directory -Force .\avatar-work | Out-Null
.\venv\Scripts\python.exe -m frontend.avatar technical .\avatar-work\technical.json
.\venv\Scripts\python.exe -m frontend.avatar export .\avatar-work\technical.json .\avatar-work\technical-frames --id avatar-articulation --size 768 --fps 24
.\venv\Scripts\python.exe -m frontend.avatar preview .\avatar-work\technical-frames
.\venv\Scripts\python.exe -m frontend.avatar neutral .\avatar-work\neutral.png
.\venv\Scripts\python.exe -m frontend.avatar sheet .\avatar-work\inspection.png
```

The export includes transparent numbered PNGs, a fixed camera for the whole clip, the editable `poses.json` sidecar, and `animation.json` with timing, source provenance and validation flags. Frame numbers in `geometryReviewFrames` and `transparentGapFrames` are one-based. The MP4 above is a visual review copy. Signroom consumes the transparent sequence.

## Authorized source motion and corrections

The [first-reference runbook](FIRST_REFERENCE.md) gives the complete PowerShell workflow for inspecting decoded landmarks, reviewing the export, registering an approved animation, and playing it in Signroom.

```powershell
.\venv\Scripts\python.exe -m frontend.avatar extract .\avatar-work\reference.mp4 .\avatar-work\reference.npz --source "Signer session A, take 03" --permission "Consent record A-03"
.\venv\Scripts\python.exe -m frontend.avatar retarget .\avatar-work\reference.npz .\avatar-work\reference-poses.json
.\venv\Scripts\python.exe -m frontend.avatar preview .\avatar-work\reference-poses.json
```

Capture a single signer facing the camera, with their face, shoulders, wrists and both hands visible. Use `--mirrored` for recordings already horizontally flipped. The archive keeps normalized landmarks, available visibility and pose-world coordinates, decoder timestamps and a SHA-256 source digest. Use `--allow-cfr-fallback` only with known constant-rate footage when the decoder timestamps are unavailable.

Tracked motion uses interpolation along the shortest angular path between compatible adjacent samples. Narrow filtering reduces small isolated position and rotation reversals near stationary joints. Source timestamps, tracking gaps, sustained changes, blinks and mouth motion are retained. Use `retarget --raw-tracking` to compare temporal filtering. Large sideways bends at the tracked distal finger joints are limited and flagged in both modes. Technical keyframes use eased transitions and independently authored holds.

To correct a pose, save a copy of the motion JSON. Use the preview time to find the nearest timestamp in `times` and its matching entry in `frames`. Edit `upper` or `lower` unit directions, the `palm` quaternion (xyzw), individual `fingers` (three local direction vectors per digit, thumb through little finger), `layer` for drawing order, or the face and body values. `rig.digit_angles` generates local directions from a spread angle and incremental joint flexions. You can insert a corrected pose and timestamp between captures if an interpolated pose needs intervention. Preview the modified file and export to a new directory. Source warning keys are zero-based.

Missing or collapsed hands, ambiguous wrist alignment, unusable shoulders, and absent facial tracks produce gaps. Strict export refuses gaps. Use `--allow-gaps` for a visible tracking-gap indicator and transparent missing frames. The geometry diagnostic flags deep digit penetration, extreme elbow or wrist angles, and close inter-hand contact for review. It samples the articulated chains and permits light surface contact. Qualified review governs approval for teaching clips. The [static alphabet installation workflow](ALPHABET_PILOTS.md#install-or-replace-alphabet-demonstrations) supports playback in normal lessons with an unreviewed prototype indicator.

## Isolated anatomical hand pilots

The alphabet exporters use `style="anatomical-v2"` with the recorded joint directions, palm quaternion, thumb calibration and camera. The five-pilot tool retains `style="anatomical-v1"` for historical comparisons.

Generate the five inspection pilots and a 26-letter compatibility report into a fresh authoring directory:

```powershell
.\venv\Scripts\python.exe -m frontend.avatar.hand_pilots avatar-work/anatomical-hand-v2 --baseline avatar-work/anatomical-hand
.\venv\Scripts\python.exe -m frontend.avatar preview avatar-work/anatomical-hand-v2/pilots/letter-j
```

The pilot command reads the current letter entries and exports B, S, O, R and J alongside matched V1 frames. It verifies that the V1 comparison assets use the same poses and playback clock. Compatibility renders sample J and Z at several timestamps and evaluate both surfaces for every saved pose. Pilot files stay in the authoring directory. The sampled clearance estimates are approximate because the soft pad profiles are directional. Use the before-and-after images to check closed loops, digit occlusion and intentional contact before replacing teaching assets.

## Verification and limitations

```powershell
.\venv\Scripts\python.exe -m frontend.tests.verify_avatar
.\venv\Scripts\python.exe -m frontend.tests.verify_ui
.\venv\Scripts\python.exe -m pytest -q
```

The visual review used the original project renders and the updated inspection sheet and native Windows preview. The initial pass exposed a narrow gap at the thumb web and a strong sleeve boundary. The thenar contour, thumb root and sleeve material were revised. The compact preview was checked at 640 × 510 logical pixels with every playback control visible at 125% and 150% effective scale. The 440 × 370 layout exercises the scroll and keyboard-focus fallback. The narrow Show a Sign verification also exercises keyboard focus and playback.

The technical sequence checks fixed bone lengths, handshape changes and depth ordering on authored poses. At 24 FPS, 30 of its 209 frames flag possible cross-hand digit penetration and six more flag close contact. The main candidate is the signer's right middle finger against the left index finger. The visible overlap was authored intentionally. The underlying pose and its drawing-order offset are preserved. The diagnostic samples the rig in 3D without that drawing offset and can miss shallow, palmar, or between-frame contact. Very tight curls and edge-on poses still compress finger silhouettes. Retargeted monocular depth cannot reliably recover hidden fingers, exact thumb-pad contact or ASL non-manual expression. The blank-video test checks real Holistic decoding and missing detections. Synthetic landmarks check retargeting and timing with known coordinates. No authorized human reference recording was available for a motion-accuracy comparison.
