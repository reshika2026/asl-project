# Windows frontend audit

The review followed a learner opening and saving a phrase, a signer opening the camera, and a user composing a message for speech. Evidence came from the running Windows QML app, its screenshots, keyboard and mouse automation, and calculated contrast for the design tokens.

| Priority | Finding and effect | Change and verification |
| --- | --- | --- |
| Medium | On the 800 px Word Mode layout, the camera pushed the editable message below the initial viewport. This hid the main action when continuous recognition was unavailable. | The composer now comes first in reading and keyboard order. The narrow screenshot shows the editor and speech controls above the camera. |
| Low | The compact navigation left very little trailing space after “Letter Recognition”. | Widened the narrow rail and rechecked it at 800 px. |
| Low | Escape in the library search worked but emitted a QML deprecation warning for the injected key event. | Bound the handler’s event parameter explicitly and reran the Escape check with QML diagnostics captured. |

| Token pair | Measured contrast |
| --- | --- |
| Main text on paper | 15.59:1 |
| Secondary text on paper | 6.14:1 |
| White text on the primary button | 6.93:1 |
| Stage text on the media backdrop | 11.57:1 |
| Focus ring on white and on the navigation rail | 5.56:1 and 4.81:1 |

The Windows harness checks all routes, search, saved records, history, the empty revision state, returning from a lesson, keyboard shortcuts, camera start and stop, editable draft retention, reduced-motion persistence and media playback. Local PNG and video test media are generated in a temporary folder. The live camera reached the baseline recognizer and produced “No hand detected”. The Windows voice accepted the message. A signer did not validate letter predictions, and audible output was not assessed by listening. Screen-reader navigation, formal accessibility conformance, reviewed teaching content, delivery codecs with alpha, and the pending service paths require separate verification.
