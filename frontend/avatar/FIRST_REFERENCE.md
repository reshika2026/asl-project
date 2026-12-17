# First authorized ASL reference

Run these blocks in order from the repository root in the same PowerShell session. They use the existing venv. The first reference needs a local video of one signer and one expression matching a Signroom lesson, a source label, and an authorization record that covers processing the recording and using the derived animation. Use a front-facing, well-lit take with the face, shoulders, elbows, wrists, and both complete hands in frame. Keep a short neutral lead-in and tail, and use a take without cuts. Keep the source and review files outside the teaching assets.

## 1. Select the recording and lesson

```powershell
Set-Location -LiteralPath 'C:\Users\Dheeren\Documents\Miniproject'
$Python = (Resolve-Path -LiteralPath '.\venv\Scripts\python.exe').Path
$Video = (Resolve-Path -LiteralPath (Read-Host 'Authorized local video path')).Path
if (-not (Test-Path -LiteralPath $Video -PathType Leaf)) { throw 'Select a video file.' }
$Source = Read-Host 'Source label or take ID'
$Permission = Read-Host 'Authorization record ID'
Get-Content -Raw '.\frontend\assets\catalog.json' | ConvertFrom-Json | Format-Table id, title
$LessonId = (Read-Host 'Matching catalog ID (for example hello, or letter-a for a letter)').Trim()
$KnownLessons = @(Get-Content -Raw '.\frontend\assets\catalog.json' | ConvertFrom-Json)
if ($LessonId -cnotin $KnownLessons.id -and $LessonId -cnotmatch '^letter-[a-z]$') {
    throw 'Use the existing catalog ID that matches the recorded expression.'
}
$Work = New-Item -ItemType Directory -Path (Join-Path $env:LOCALAPPDATA ('Signroom\avatar-work\reference-' + ([guid]::NewGuid()).ToString('N'))) -Force
$Work = $Work.FullName
$Landmarks = Join-Path $Work 'source.npz'
$Inspection = Join-Path $Work 'landmark-inspection'
$Poses = Join-Path $Work 'retargeted.json'
$Corrected = Join-Path $Work 'corrected.json'
$Frames = Join-Path $Work $LessonId
```

## 2. Extract and inspect landmarks

```powershell
& $Python -m frontend.avatar extract $Video $Landmarks --source $Source --permission $Permission
if ($LASTEXITCODE -ne 0) { throw 'Landmark extraction failed.' }
& $Python -m frontend.avatar inspect-landmarks $Landmarks $Inspection --video $Video
if ($LASTEXITCODE -ne 0) { throw 'Landmark inspection failed.' }
Import-Csv (Join-Path $Inspection 'landmarks.csv') | Format-Table
Invoke-Item -LiteralPath $Inspection
```

The inspection folder contains per-frame coverage and overlays for the first, middle, and last source frames. Compare wrists and finger landmarks against the video. A zero in `body_arm_points_reliable`, either hand below 21 points, or missing face points warrants inspection. Percentages or counts alone cannot detect swapped fingers or bad depth. To inspect other frames, use their one-based source numbers and a new output folder.

```powershell
$MoreFrames = @((Read-Host 'Source frame numbers separated by spaces') -split '\s+' |
    Where-Object { $_ } | ForEach-Object { [int]$_ })
$Detail = Join-Path $Work ('landmark-detail-' + ([guid]::NewGuid()).ToString('N'))
& $Python -m frontend.avatar inspect-landmarks $Landmarks $Detail --video $Video --frames $MoreFrames
if ($LASTEXITCODE -ne 0) { throw 'Selected-frame inspection failed.' }
Invoke-Item -LiteralPath $Detail
```

If the original video pixels are mirrored, add `--mirrored` to extraction and use a fresh NPZ path. The overlay uses the same orientation correction. Add `--allow-cfr-fallback` only when timestamp extraction fails for a source with a known constant frame rate.

## 3. Retarget

```powershell
& $Python -m frontend.avatar retarget $Landmarks $Poses
if ($LASTEXITCODE -ne 0) { throw 'Retargeting failed.' }
```

Read `warnings` in `retargeted.json`. Keys for source-frame warnings are zero-based. A `null` pose indicates unusable tracking. Use the source overlays to distinguish tracker errors from render occlusion.

## 4. Preview and correct

```powershell
& $Python -m frontend.avatar preview $Poses
if ($LASTEXITCODE -ne 0) { throw 'Retargeted preview failed.' }
Copy-Item -LiteralPath $Poses -Destination $Corrected
notepad.exe $Corrected
```

Compare the avatar and source motion at matching timestamps. Use the full, left-hand, and right-hand views and step through motion, mouth and brows, handshape changes, and contact. After saving an edit, close and reopen the preview using the block below. The preview's frame numbers count rendered frames. Use its timestamp to find or insert the corresponding source key in the JSON's parallel `times` and `frames` arrays. Leave timestamps strictly increasing from zero. Each hand stores five digit chains from thumb through little finger, with three local direction vectors per digit. Each palm orientation is an xyzw quaternion. Use `layer` only to correct drawing order after comparing against the source. If missing landmarks make a pose or transition ambiguous, use a clearer authorized take.

```powershell
& $Python -m frontend.avatar preview $Corrected
if ($LASTEXITCODE -ne 0) { throw 'Corrected preview failed.' }
```

## 5. Export transparent PNG frames

```powershell
& $Python -m frontend.avatar export $Corrected $Frames --id $LessonId --size 768 --fps 24
if ($LASTEXITCODE -ne 0) { throw 'Strict export failed. Review the reported gaps before continuing.' }
& $Python -m frontend.avatar preview $Frames
if ($LASTEXITCODE -ne 0) { throw 'Exported preview failed.' }
Get-FileHash -LiteralPath $Video, (Join-Path $Frames 'poses.json') -Algorithm SHA256 |
    Format-Table Path, Hash -AutoSize
```

Export creates transparent PNGs, timing and geometry review information in `animation.json`, and the exact pose sidecar for this export. Keep `--allow-gaps` for development inspection. A second export after corrections needs a fresh destination or a new work folder.

## 6. Register after human review

Have a qualified ASL reviewer compare the exact exported animation to the authorized recording. Confirm the expression, orientation, fingers and thumb, motion and timing, contact, and non-manual signals. Resolve or explicitly review any geometry flags. The reviewer supplies a UTF-8 JSON approval record with these fields.

| Field | Required value |
| --- | --- |
| `approved` | JSON boolean `true` following actual approval |
| `reviewer` | Reviewer name or identifier |
| `recordId` | ID of the review record |
| `lessonId` | Matching Signroom lesson ID |
| `sourceSha256` | SHA-256 of the reviewed source video |
| `poseSha256` | SHA-256 of the exact exported `poses.json` |

Stop at preview while approval is pending. The following block adds a new entry to `teaching.json` and copies only the numbered PNGs. It rejects an existing entry or asset directory so a previously installed lesson cannot be replaced by accident.

```powershell
$ReviewPath = (Resolve-Path -LiteralPath (Read-Host 'Completed reviewer approval JSON path')).Path
@'
import hashlib
import json
from pathlib import Path
import re
import shutil
import sys
from tempfile import TemporaryDirectory

lesson, exported, approval = sys.argv[1:]
exported, approval = Path(exported), Path(approval)
assets = Path("frontend/assets").resolve()
catalog = json.loads((assets / "catalog.json").read_text(encoding="utf-8"))
if lesson not in {entry["id"] for entry in catalog} and not re.fullmatch(r"letter-[a-z]", lesson):
    raise SystemExit("Unknown lesson ID.")
manifest = json.loads((exported / "animation.json").read_text(encoding="utf-8"))
record = json.loads(approval.read_text(encoding="utf-8-sig"))
if (manifest["id"] != lesson or manifest["reviewStatus"] != "pending-human-review"
        or manifest["transparentGapFrames"] or manifest["asset"]["type"] != "frames"):
    raise SystemExit("Choose the strict, non-technical export for this lesson.")
pose_hash = hashlib.sha256((exported / "poses.json").read_bytes()).hexdigest()
source_hash = manifest["provenance"].get("sha256", "")
if (record.get("approved") is not True or record.get("lessonId") != lesson
        or not all(isinstance(record.get(key), str) and record[key].strip() for key in ("reviewer", "recordId"))
        or not source_hash or str(record.get("sourceSha256", "")).lower() != source_hash
        or str(record.get("poseSha256", "")).lower() != pose_hash):
    raise SystemExit("Reviewer approval does not match this source and pose export.")
expected = [exported / f"frame_{n:04d}.png" for n in range(1, manifest["frameCount"] + 1)]
if not expected or expected != sorted(exported.glob("frame_*.png")):
    raise SystemExit("Exported frame set does not match its manifest.")

teaching_file = assets / "teaching.json"
teaching = json.loads(teaching_file.read_text(encoding="utf-8")) if teaching_file.exists() else {}
destination = assets / lesson
if not isinstance(teaching, dict) or lesson in teaching or destination.exists():
    raise SystemExit("Teaching manifest is invalid, or this lesson already has an entry or asset directory.")
teaching[lesson] = {
    "reviewed": True,
    "reviewStatus": "approved",
    "reviewRecord": record["recordId"],
    "asset": {"type": "frames", "path": lesson, "fps": manifest["fps"]},
}
with TemporaryDirectory(dir=assets, prefix=".install-") as temporary:
    staging = Path(temporary)
    clip = staging / "clip"
    clip.mkdir()
    for frame in expected:
        shutil.copy2(frame, clip / frame.name)
    new_manifest = staging / "teaching.json"
    new_manifest.write_text(json.dumps(teaching, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    clip.rename(destination)
    try:
        new_manifest.replace(teaching_file)
    except OSError:
        destination.rename(clip)
        raise
print(f"Registered {lesson} in {teaching_file}.")
'@ | & $Python - $LessonId $Frames $ReviewPath
if ($LASTEXITCODE -ne 0) { throw 'Teaching asset registration failed.' }
```

## 7. Play in Signroom

```powershell
& $Python -m frontend
```

Restart Signroom if it was open during installation. Sign in and use **Learn** to find the lesson by title, or **Learn → Alphabet** for a letter. Open the lesson and select **Play**. Use **Replay**, the timeline, or the speed selector to verify the installed clip.
