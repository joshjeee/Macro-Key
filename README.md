# MacroKey (AliExpress 3-key macro pad)

A small Windows desktop app with a visual interface for assigning three buttons to applications, files, or Windows shortcuts.

## Build / download
Every push to `main` or manual workflow run builds a standalone Windows executable with GitHub Actions. Open the **Actions** tab, select **Build Windows EXE**, then download the `MacroKey-Windows` artifact from the completed run. The ZIP contains `MacroKey.exe`.

To publish a permanent GitHub Release, create and push a version tag such as `v1.0.0`.

## Use
1. Run `MacroKey.exe`.
2. Enter a label for each of the three buttons.
3. Click **Browse** and choose an `.exe`, `.lnk`, `.bat`, `.cmd`, or `.url`.
4. Click **Save settings**.
5. Click a large tile to test launching its assigned app.

Settings are stored in `%APPDATA%\MacroKey\settings.json`.

## Hardware note
This first build is the visual PC-side launcher and button configurator. It does not yet listen to the physical macro pad's USB key events. The referenced VMacropad project describes common CH55x/CH57x devices (often VID 1189, PID 8890), but the exact device and HID report/protocol must be confirmed before mapping physical key presses. The app can be used to configure and test launches in the meantime.

## Build locally
```powershell
python -m pip install pyinstaller
pyinstaller --noconfirm --clean --onefile --windowed --name MacroKey main.py
```
