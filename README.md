# MacroKey – AliExpress 3-key macro pad

MacroKey is a one-time Windows configuration utility for supported three-key USB macro pads.

## How it works

1. Choose an application for each of the three keys.
2. Click **Program Keys** while the keypad is connected.
3. MacroKey creates Windows Start Menu shortcuts for the selected applications and assigns each shortcut a hotkey.
4. MacroKey writes the corresponding hotkey triggers to the keypad.

After setup, close MacroKey. It does not need to remain open or run in the background. Windows handles the shortcut hotkeys through its normal shell/shortcut mechanism.

## What remains on the PC

- `%APPDATA%\\MacroKey\\settings.json` — your saved button names and application paths.
- `%APPDATA%\\Microsoft\\Windows\\Start Menu\\Programs\\MacroKey\\Button 1.lnk` (and Button 2/3) — Windows shortcuts that associate the hotkeys with the selected applications.

These are ordinary data and shortcut files, not a MacroKey process, service, startup task, or background listener. The shortcuts must remain for the physical keys to launch the assigned applications. Removing them will remove the Windows-side hotkey mappings.

## Hardware compatibility

The physical integration uses the HID protocol and default USB VID `0x1189` / PID `0x8890` associated with the VMacropad project. Not every visually similar AliExpress pad uses the same controller or protocol. The app sends configuration reports; it does not flash firmware.

## Build and download

Every push to `main` or manual workflow run builds a standalone Windows executable. Open **Actions**, select **Build Windows EXE**, then download the `MacroKey-Windows` artifact from the completed run. The ZIP contains `MacroKey.exe`.

## Local build

```powershell
python -m pip install pyinstaller hidapi pywin32
pyinstaller --noconfirm --clean --onefile --windowed --name MacroKey --collect-all hid --hidden-import=win32com.client --hidden-import=pythoncom --hidden-import=pywintypes main.py
```
