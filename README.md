# MacroKey – AliExpress 3-key macro pad

MacroKey is a small Windows desktop launcher for the common CH55x/CH57x three-key macro pads using USB VID `0x1189` and PID `0x8890`.

## Features
- Configure three app/file/shortcut launch targets.
- Click the large on-screen buttons to test them.
- Detect and program the supported macro pad.
- Physical key 1/2/3 are programmed as Ctrl+Alt+Shift+F13/F14/F15 triggers.
- Settings are stored in `%APPDATA%\MacroKey\settings.json`.

## Build and download
Every push to `main` or manual workflow run builds a standalone Windows executable. Open **Actions**, select **Build Windows EXE**, then download the `MacroKey-Windows` artifact from the completed run. The ZIP contains `MacroKey.exe`.

## Important hardware compatibility
The physical integration uses the HID protocol and default VID/PID documented by the VMacropad project. Not every visually similar AliExpress pad uses the same controller or protocol. If yours has a different VID/PID or firmware, this build may not detect or program it. Connect the pad, click **Connect / Program**, and check the connection status. The app does not flash firmware; it sends the pad's normal configuration reports.

The global keyboard listener catches the three programmed trigger combinations and launches the matching app. On some Windows setups, keyboard hooks may require running MacroKey with the same or higher privilege level as the target application.

## Local build
```powershell
python -m pip install pyinstaller hidapi keyboard
pyinstaller --noconfirm --clean --onefile --windowed --name MacroKey --collect-all hid main.py
```
