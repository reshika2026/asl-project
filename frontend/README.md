# SignaLingua

SignaLingua is the native Windows frontend for the ASL learning and communication project.

## Launch

Run from the repository root with Python 3.11. The existing `venv` can be used if present.

```powershell
.\venv\Scripts\python.exe -m pip install -r frontend/requirements.txt
.\venv\Scripts\python.exe -m frontend
```

For live static letters, use an environment that also has this repository's recognition dependencies. The frontend detects their absence and still runs. The existing `app.py` continues to launch the standalone recognizer.

## Experience

Create a local account or sign in from Welcome. Choose **Remember me on this device** to open Learn automatically on future launches under the same Windows user. Leave it unchecked for a session that ends when SignaLingua closes. Sign out under Settings to clear the session and return to Welcome.

Saved lessons, history, preferences, and assessed practice belong to the active SignaLingua account. On upgrade, existing device-wide records are imported if the database has exactly one registered account. Records with ambiguous ownership are retained in the legacy tables without being displayed in any account. The old automatic session is retired on upgrade. Sign in once to choose whether to remember the account.

| Entry | Main flow | Recovery |
| --- | --- | --- |
| Learn | Search an everyday phrase, open its lesson, view the demonstration, then choose Practice | Preserve the library filter and search when returning. Save the lesson or reopen it from History. Revision uses due items when the scheduler is connected. |
| Show a Sign | Type or dictate English, find a reviewed expression and open its clip | Keep the original prompt. Offer nearby catalog entries, the Learn library, or explicit fingerspelling for names. |
| Letter Recognition | Start the camera, hold a supported handshape, read the stable candidate, optionally speak it | Show camera and inference state separately. Stop the camera on leaving. |
| Word Mode | Start a signing session, review recognized text and suggestions, edit and speak | Preserve the draft across navigation. Suggestions require explicit acceptance. Manual composition works without recognition. |

Learn opens as the home screen, so a beginner can immediately look up “Thank you” without starting an alphabet course. Alphabet and structured groups are sibling views within Learn. Settings is secondary navigation. On navigation, focus moves to the new page heading and Tab follows the visible reading order. F6 returns focus to the active navigation item. Escape returns from a lesson or practice.

The visual system uses Segoe UI, warm paper, deep ink, a lilac action color, and dark high-contrast media stages. Headlines use size and weight, while short supporting labels are quieter. Shared buttons expose focus outlines and 44 px targets. Split workspaces stack when their content columns no longer fit. Reduced motion removes route fades without changing playback behaviour.

Judge walkthrough. Find “Thank you”, open and save it, then find it under Saved. With a reviewed clip installed, play it and replay at half speed. With the camera and baseline available, open Letter Recognition and check that a held static handshape yields a candidate. Switch to Word Mode, edit a message, and choose Speak.
