# Static alphabet pilots

Alphabet previews show one isolated articulated hand. Upper-body word and phrase workflows still use [the original authoring tools](FIRST_REFERENCE.md). This batch accepts the 24 static letters and rejects J and Z.

## Source and selection

Use the original SignAlphaSet V3 videos. The archive may remain outside the project. This batch reads only the specified ZIP member into a temporary working folder and removes the temporary clip when the attempt finishes. It retains the exact member path, source clip SHA-256 and attribution in each output. Prefer a short, clearly labeled original take with the whole hand visible. Review the source's actual anatomical hand and camera mirroring. The detector assumes selfie-mirrored input, so the batch normalizes to camera convention and interprets its label accordingly.

The pilot selects a reviewed zero-based source frame and checks it against its immediate neighbors about 0.1 seconds away. Without a frame override, it checks three short bursts across the take. A burst must have one in-frame hand of the stated side in all three samples and pass wrist and wrist-relative landmark stability checks. The MediaPipe classification score describes handedness confidence. It does not measure signing correctness or individual joint accuracy.

The manifest is a map from letters to one to three ordered candidate objects. Each candidate needs `path`, `side` (anatomical `right` or `left`), `mirrored` (boolean), `source`, `license`, and `credit`. For an archive set `path` to the ZIP and `member` to the original video member. For an existing local video use its path and omit `member`. Optionally set `frame` to the zero-based frame to inspect. Relative paths resolve beside the manifest. The source for these pilots is [SignAlphaSet V3, CC BY 4.0](https://data.mendeley.com/datasets/8fmvr9m98w/3), DOI 10.17632/8fmvr9m98w.3, by Bindu Garg, Manisha Kasar, Achyut Kashyap, Amber Vats, Gunjan Sharma and Aditya Hange.

## Export and preview the three pilots

From the project root in PowerShell:

```powershell
.\venv\Scripts\python.exe -m frontend.avatar.alphabet_batch .\avatar-work\static-alphabet\references.json .\avatar-work\static-alphabet\review
Get-Content .\avatar-work\static-alphabet\review\report.json
.\venv\Scripts\python.exe -m frontend.avatar preview .\avatar-work\static-alphabet\review\letter-a
.\venv\Scripts\python.exe -m frontend.avatar preview .\avatar-work\static-alphabet\review\letter-b
.\venv\Scripts\python.exe -m frontend.avatar preview .\avatar-work\static-alphabet\review\letter-c
```

Each export contains a two-second hold as two identical transparent 768 × 768 PNGs at one frame per second, a side-by-side source comparison, fitted hand parameters, sampled frame offsets, and fit and geometry diagnostics. The source comparison uses the same camera-plane scale and wrist anchor as the render. The model uses fixed finger lengths, fitted flexion and thumb directions, and a short beveled wrist cut. Occluded joints and depth are estimated from the image and the landmark model. The fit error measures agreement with estimated image landmarks. It does not establish anatomical or linguistic accuracy.

Rerun the batch to reuse completed exports when source bytes, selected frame, metadata, and pipeline settings match. Failed attempts are recorded and can be retried. A changed input needs a fresh output directory to preserve existing review artifacts.

## Manual inspection and batch gate

Open each `comparison.png` and the corresponding preview. Compare finger and thumb placement, palm orientation, silhouette, and any overlap. Record the human inspector and the hashes of the exact rendered `frame_0001.png` files in a JSON receipt of the form `{"reviewer":"...","inspected":{"A":"...","B":"...","C":"..."}}`. Obtain each digest with `Get-FileHash -Algorithm SHA256`. The two held frames are byte-identical.

After all three have been inspected and the rest of the manifest has been curated, use `--letters DEFGHIKLMNOPQRSTUVWXY --pilot-review PATH` with the same output directory. This receipt permits draft generation. The authoring exports stay outside `frontend/assets` with `reviewed: false` and `reviewStatus: pending-human-review`.

## Reference-guided revisions

Use the existing `review` and `qc-hold` directories as the baseline. `static_alphabet_guides.json` ties each guide to the original frame, anatomical side and rendered draft hash. It records the alternate SignAlphaSet views, review findings and pending QC disposition. New guides should describe the visible evidence and any inferred depth before changing a pose.

```powershell
.\venv\Scripts\python.exe -m frontend.avatar.alphabet_corrections ..\ASL_dynamic.zip avatar-work/static-alphabet avatar-work/static-alphabet/corrections-v1
.\venv\Scripts\python.exe avatar-work/static-alphabet/build-sheet.py --revision avatar-work/static-alphabet/corrections-v1
.\venv\Scripts\python.exe -m frontend.tests.verify_static_alphabet avatar-work/static-alphabet/corrections-v1
```

Each candidate directory keeps the original detected landmarks and automatic fit alongside the corrected `hand-pose.json`, `correction.json`, before-and-after board, and source comparison. `load_static_arm` reads both pose versions. A corrected pose can specify a calibrated thumb length multiplier, local digit directions and a palm quaternion. The same 3D joints feed the contact checks and the renderer's depth buffer. Contact measurements use sampled elliptical pad proxies and the visibility measurements use the actual rasterized surface. Confirm shape and placement visually, especially for occluded thumb positions.

The revision's quality report and contact sheet point to the selected draft for each static letter, including the candidates still on QC hold. The playback command exercises the normal lesson player and validates its installed assets against the authoring revision. All 24 lesson assets remain pending qualified ASL review.

## Install or replace alphabet demonstrations

From the repository root in PowerShell:

```powershell
# Install the selected export for every letter in a complete revision.
.\venv\Scripts\python.exe -m frontend.avatar.install_alphabet .\avatar-work\static-alphabet\corrections-v1

# Replace selected letters from a newer batch.
.\venv\Scripts\python.exe -m frontend.avatar.install_alphabet <revision-folder> --letters MN

# Install an individual export with animation.json, draft.json, hand-pose.json and its PNGs.
.\venv\Scripts\python.exe -m frontend.avatar.install_alphabet <letter-export-folder>

.\venv\Scripts\python.exe -m frontend
```

The installer keeps the lesson ID and base directory stable, such as `letter-a` and `frontend/assets/alphabet/letter-a`. Each bundle has a content-hashed revision directory. `frontend/assets/teaching.json` selects the active revision, so reopening a lesson picks up new frames even if Signroom was open during installation. Already-open players can finish using their previous revision. Rerunning the same install reuses the bundle. Each installed bundle carries its hand pose and available correction metadata. Refer to the teaching entry for the source archive member, attribution and review status. Keep comparisons, source footage, and other authoring intermediates in `avatar-work`.

Prototype content plays in the normal alphabet lessons. M and N keep their QC warnings until their corrected exports carry a resolved disposition. Practice assessment and the separate fingerspelling sequence continue to require reviewed references.

To approve a static demonstration after qualified ASL review, pass that person's JSON approval record with `--approval <review-record.json>` and the exact single-letter export folder. The record supplies `approved: true`, `reviewer`, `recordId`, `lessonId`, `sourceSha256`, the SHA-256 of `hand-pose.json` as `poseSha256`, and the rendered frame hash as `frameSha256`. A QC hold must be resolved before approval. The installer preserves the approval record and requires new approval before replacing approved content. The existing approval procedure for upper-body exports remains in the [first-reference runbook](FIRST_REFERENCE.md).

## Dynamic J and Z

Generate a fresh authoring revision from the local archive, inspect the side-by-side videos, keyframes and trajectories, then install the selected draft through the same installer.

```powershell
.\venv\Scripts\python.exe -m frontend.avatar.alphabet_motion ..\ASL_dynamic.zip avatar-work/dynamic-alphabet
.\venv\Scripts\python.exe -m frontend.avatar.install_alphabet avatar-work/dynamic-alphabet
.\venv\Scripts\python.exe -m frontend.tests.verify_dynamic_alphabet avatar-work/dynamic-alphabet
```

The authoring command accepts `--letters J` or `--letters Z` and reuses an exact cached export in the same directory. Use a fresh output directory when the rig or source selection changes. Each export stores source timestamps, separate video and independent detections, the fitted `hand-motion.json`, and the frame hashes. The motion uses a fixed camera across each clip. The numbered transparent frames play at 30 FPS with the existing speed selector.

Dynamic approval uses the same review record fields, with the SHA-256 of `hand-motion.json` as `poseSha256`. Use `framesSha256` for the SHA-256 of the concatenated lowercase PNG hashes in frame order, encoded as ASCII with no separator. The prototype label and QC rules apply until the exact export is approved.

### Teaching pace for J

The normal lesson uses a separately rendered teaching version of J. The source-speed export remains in the dynamic authoring directory. Generate and install a teaching revision from that J export with:

```powershell
.\venv\Scripts\python.exe -m frontend.avatar.j_teaching avatar-work/dynamic-alphabet/letter-j avatar-work/j-teaching/letter-j
.\venv\Scripts\python.exe -m frontend.avatar.install_alphabet avatar-work/j-teaching/letter-j
.\venv\Scripts\python.exe -m frontend.tests.verify_dynamic_alphabet avatar-work/dynamic-alphabet --teaching-j avatar-work/j-teaching/letter-j
```

Use a fresh teaching output directory for another render. To restore source speed, install just `avatar-work/dynamic-alphabet/letter-j` through the same installer and reopen the J lesson.
