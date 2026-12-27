import json
import os
import sys
import threading
import time
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox

try:
    import hid
except ImportError:
    hid = None

try:
    import win32com.client
except ImportError:
    win32com = None

APP = "MacroKey"
CONFIG = Path(os.environ.get("APPDATA", Path.home())) / APP / "settings.json"
SHORTCUT_DIR = Path(os.environ.get("APPDATA", Path.home())) / r"Microsoft\Windows\Start Menu\Programs\MacroKey"
OLD_STARTUP_SCRIPT = Path(os.environ.get("APPDATA", Path.home())) / r"Microsoft\Windows\Start Menu\Programs\Startup\MacroKey Background.vbs"

VID, PID = 0x1189, 0x8890
REPORT_ID = 0x03
ACTION_IDS = (1, 2, 3)
TRIGGER_CODES = (104, 105, 106)  # HID usages F13, F14, F15
TRIGGER_MODIFIERS = 0x07         # Ctrl + Alt + Shift
LED_MODES = {
    "Off (Mode 0)": 0,
    "Static / steady / blink last key (Mode 1)": 1,
    "Breathing / wave / shock / cycle / running light (Mode 2)": 2,
    "Shock2 / reverse wave / neon / rainbow (Mode 3)": 3,
    "Press / light on press / reactive (Mode 4)": 4,
    "White backlight (Mode 5)": 5,
    "Unknown mode 6 (experimental)": 6,
    "Unknown mode 7 (experimental)": 7,
    "Unknown mode 8 (experimental)": 8,
}
LED_COLORS = {
    "White / random / default (0)": 0,
    "Red (1)": 1,
    "Orange (2)": 2,
    "Yellow (3)": 3,
    "Green (4)": 4,
    "Cyan (5)": 5,
    "Blue (6)": 6,
    "Purple (7)": 7,
}
LED_PROTOCOLS = {
    "8890 mode-only · B0 18 (recommended)": "mode_only",
    "Legacy colour + mode · B0 08": "legacy_color",
    "Packed colour + mode · B0 18 (experimental)": "packed_color",
    "Extended LED record · FE B0": "extended",
    "Extended LED record + commit (experimental)": "extended_commit",
}
HOTKEYS = ("CTRL+ALT+SHIFT+F13", "CTRL+ALT+SHIFT+F14", "CTRL+ALT+SHIFT+F15")
DEFAULTS = [{"name": f"Button {i+1}", "path": ""} for i in range(3)]


def load_settings():
    try:
        items = json.loads(CONFIG.read_text(encoding="utf-8")).get("buttons", [])
        return [
            {
                "name": str(items[i].get("name", DEFAULTS[i]["name"])),
                "path": str(items[i].get("path", "")),
            } if i < len(items) and isinstance(items[i], dict) else DEFAULTS[i].copy()
            for i in range(3)
        ]
    except (OSError, ValueError, TypeError):
        return [x.copy() for x in DEFAULTS]


def launch_target(target):
    if target and Path(target).exists():
        os.startfile(target)


def remove_legacy_startup():
    # Remove the startup entry created by older MacroKey builds.
    try:
        OLD_STARTUP_SCRIPT.unlink(missing_ok=True)
    except OSError:
        pass


def create_windows_shortcuts(items):
    """Register app launch hotkeys through ordinary Windows .lnk shortcuts.

    Explorer handles these shortcuts; MacroKey does not need to stay running.
    """
    if win32com is None:
        raise RuntimeError("Windows shortcut support is unavailable. Reinstall the latest MacroKey build.")

    SHORTCUT_DIR.mkdir(parents=True, exist_ok=True)
    shell = win32com.client.Dispatch("WScript.Shell")
    for i, item in enumerate(items):
        shortcut_path = SHORTCUT_DIR / f"Button {i + 1}.lnk"
        target = item["path"].strip()

        if not target:
            try:
                shortcut_path.unlink(missing_ok=True)
            except OSError:
                pass
            continue

        target_path = Path(target)
        if not target_path.exists():
            raise FileNotFoundError(f"Button {i + 1}: cannot find {target}")

        shortcut = shell.CreateShortcut(str(shortcut_path))
        shortcut.TargetPath = str(target_path)
        shortcut.WorkingDirectory = str(target_path.parent)
        shortcut.Description = f"MacroKey - {item['name']}"
        shortcut.Hotkey = HOTKEYS[i]
        shortcut.WindowStyle = 1
        shortcut.IconLocation = str(target_path)
        shortcut.Save()


class MacroPad:
    def __init__(self):
        self.dev = None
        self.mode = None

    def connect(self):
        if not hid:
            return False, "HID library is unavailable"
        try:
            devices = hid.enumerate(VID, PID)
            if not devices:
                return False, "Macro pad not found (VID 1189 / PID 8890)"
            chosen = next(
                (d for d in devices if d.get("interface_number") == 1),
                next((d for d in devices if "mi_01" in str(d.get("path", "")).lower()), devices[0])
            )
            self.dev = hid.device()
            self.dev.open_path(chosen["path"])
            return True, "Macro pad detected"
        except Exception as exc:
            self.dev = None
            return False, f"Could not open macro pad: {exc}"

    def write(self, payload):
        if not self.dev:
            return False
        packet = [REPORT_ID] + list(payload) + [0] * (64 - len(payload))
        modes = [self.mode] if self.mode else ["output", "feature"]
        modes = [m for m in modes if m] + [m for m in ("output", "feature") if m not in modes]
        for mode in modes:
            try:
                result = self.dev.write(packet) if mode == "output" else self.dev.send_feature_report(packet)
                if result >= 0:
                    self.mode = mode
                    return True
            except Exception:
                continue
        return False

    def program_launch_keys(self, led_mode, led_color=0, led_protocol="mode_only"):
        if not self.dev:
            connected, _ = self.connect()
            if not connected:
                return False
        ok = True
        for action, code in zip(ACTION_IDS, TRIGGER_CODES):
            ok = self.write([action, 1, 1, 0, TRIGGER_MODIFIERS, 0]) and ok
            ok = self.write([action, 1, 1, 1, TRIGGER_MODIFIERS, code]) and ok
            time.sleep(0.025)

        led_mode = int(led_mode) & 0x0F
        led_color = int(led_color) & 0x0F
        if led_mode in (0, 5):
            led_color = 0  # Off and fixed-white modes ignore selected color.
        led_code = (led_color << 4) | led_mode

        if led_protocol == "mode_only":
            # CH57x-2 / 1189:8890 mode-only dialect used by ch57x-keyboard-tool
            # and other configurators: A1 <layer>, B0 18 <mode>, AA A1.
            ok = self.write([0xA1, 0x01]) and ok
            ok = self.write([0xB0, 0x18, led_mode]) and ok
            ok = self.write([0xAA, 0xA1]) and ok
        elif led_protocol == "legacy_color":
            # Decompiled MINI Keyboard legacy LED function:
            # B0 08 <(colour << 4) | mode>, followed by the LED flash commit.
            ok = self.write([0xB0, 0x08, led_code]) and ok
            ok = self.write([0xAA, 0xA1]) and ok
        elif led_protocol == "packed_color":
            # Experimental combination: retain the 8890 layer-aware B0 18
            # command but pack the selected color into the high nibble.
            ok = self.write([0xA1, 0x01]) and ok
            ok = self.write([0xB0, 0x18, led_code]) and ok
            ok = self.write([0xAA, 0xA1]) and ok
        elif led_protocol in ("extended", "extended_commit"):
            # Extended LED record used by other firmware variants:
            # FE B0 <layer> 08 ... 01 <layer> <(colour << 4) | mode>.
            ok = self.write([
                0xFE, 0xB0, 0x01, 0x08, 0x00, 0x00,
                0x00, 0x00, 0x00, 0x01, 0x01, led_code
            ]) and ok
            if led_protocol == "extended_commit":
                ok = self.write([0xFD, 0xFE, 0xFF]) and ok
        else:
            return False
        return ok

    def close(self):
        try:
            if self.dev:
                self.dev.close()
        except Exception:
            pass
        self.dev = None


class MacroKeyApp:
    def __init__(self, root):
        self.root = root
        self.root.title("MacroKey")
        self.root.geometry("760x760")
        self.root.minsize(700, 710)
        self.root.configure(bg="#10131a")
        self.items = load_settings()
        self.led_mode = tk.StringVar(value=self.load_led_mode())
        self.led_color = tk.StringVar(value=self.load_led_color())
        self.led_protocol = tk.StringVar(value=self.load_led_protocol())
        self.fields, self.tiles = [], []
        self.pad = MacroPad()
        self.status = tk.StringVar(value="Ready to configure your three keys")
        remove_legacy_startup()
        self.build()
        self.update_tiles()
        self.root.protocol("WM_DELETE_WINDOW", self.close)

    def load_led_mode(self):
        default = "Breathing / wave / shock / cycle / running light (Mode 2)"
        old_names = {
            "Off": "Off (Mode 0)",
            "Breathing": default,
            "Running light (Breathing)": default,
            "Running light / shock / cycle (Mode 2)": default,
            "First-to-last glow / breathing (Mode 2)": default,
            "Blink last key (Reactive)": "Static / steady / blink last key (Mode 1)",
            "Steady on / blink last key (Mode 1)": "Static / steady / blink last key (Mode 1)",
            "Steady / blink last key / backlight (Mode 1)": "Static / steady / blink last key (Mode 1)",
        }
        try:
            value = json.loads(CONFIG.read_text(encoding="utf-8")).get("led_mode", default)
            value = old_names.get(value, value)
            return value if value in LED_MODES else default
        except (OSError, ValueError, TypeError):
            return default

    def load_led_color(self):
        default = "White / random / default (0)"
        old_names = {
            "Default": default,
            "White": default,
            "White / default (0)": default,
            "Red": "Red (1)",
            "Orange": "Orange (2)",
            "Yellow": "Yellow (3)",
            "Green": "Green (4)",
            "Cyan": "Cyan (5)",
            "Blue": "Blue (6)",
            "Purple": "Purple (7)",
        }
        try:
            value = json.loads(CONFIG.read_text(encoding="utf-8")).get("led_color", default)
            value = old_names.get(value, value)
            return value if value in LED_COLORS else default
        except (OSError, ValueError, TypeError):
            return default

    def load_led_protocol(self):
        default = "8890 mode-only · B0 18 (recommended)"
        try:
            value = json.loads(CONFIG.read_text(encoding="utf-8")).get("led_protocol", default)
            return value if value in LED_PROTOCOLS else default
        except (OSError, ValueError, TypeError):
            return default

    def label(self, parent, text, size=10, color="#e5e7eb", weight="normal"):
        return tk.Label(parent, text=text, font=("Segoe UI", size, weight),
                        fg=color, bg=parent.cget("bg"))

    def build(self):
        top = tk.Frame(self.root, bg="#10131a")
        top.pack(fill="x", padx=28, pady=(22, 8))
        self.label(top, "MACROKEY", 22, "#ffffff", "bold").pack(anchor="w")
        self.label(top, "Three-key app launcher · configure once per PC", 10, "#9ca3af").pack(anchor="w", pady=(3, 0))

        statusrow = tk.Frame(self.root, bg="#1c2230", padx=14, pady=10)
        statusrow.pack(fill="x", padx=28, pady=(14, 18))
        self.status_label = tk.Label(statusrow, textvariable=self.status, font=("Segoe UI", 9),
                                     fg="#fbbf24", bg="#1c2230", anchor="w")
        self.status_label.pack(fill="x", expand=True)

        self.label(self.root, "QUICK LAUNCH · ALSO WORKS WITH THE PHYSICAL KEYS", 10,
                   "#a5b4fc", "bold").pack(anchor="w", padx=28, pady=(4, 10))
        grid = tk.Frame(self.root, bg="#10131a")
        grid.pack(fill="x", padx=28)
        for i in range(3):
            card = tk.Frame(grid, bg="#1c2230", padx=10, pady=10)
            card.pack(side="left", fill="both", expand=True, padx=(0 if i == 0 else 9, 0))
            button = tk.Button(card, text="", command=lambda n=i: self.launch(n),
                               font=("Segoe UI", 13, "bold"), fg="white", bg="#30394c",
                               activebackground="#5365a0", activeforeground="white",
                               relief="flat", cursor="hand2", height=4, wraplength=150)
            button.pack(fill="both", expand=True)
            self.tiles.append(button)

        self.label(self.root, "ASSIGN AN APPLICATION TO EACH KEY", 10, "#a5b4fc", "bold").pack(
            anchor="w", padx=28, pady=(26, 10))
        area = tk.Frame(self.root, bg="#10131a")
        area.pack(fill="x", padx=28)
        for i in range(3):
            row = tk.Frame(area, bg="#10131a")
            row.pack(fill="x", pady=6)
            name = tk.Entry(row, width=15, font=("Segoe UI", 10), relief="flat",
                            bg="#1c2230", fg="white", insertbackground="white")
            name.insert(0, self.items[i]["name"])
            name.pack(side="left", ipady=9, padx=(0, 9))
            path = tk.Entry(row, font=("Segoe UI", 9), relief="flat",
                            bg="#1c2230", fg="#cbd5e1", insertbackground="white")
            path.insert(0, self.items[i]["path"])
            path.pack(side="left", fill="x", expand=True, ipady=9, padx=(0, 9))
            tk.Button(row, text="Browse", command=lambda e=path: self.browse(e),
                      font=("Segoe UI", 9, "bold"), bg="#30394c", fg="white",
                      activebackground="#5365a0", relief="flat", cursor="hand2",
                      padx=14, pady=7).pack(side="right")
            self.fields.append((name, path))

        lighting = tk.Frame(self.root, bg="#1c2230", padx=12, pady=9)
        lighting.pack(fill="x", padx=28, pady=(18, 0))

        mode_row = tk.Frame(lighting, bg="#1c2230")
        mode_row.pack(fill="x")
        self.label(mode_row, "LIGHTING MODE", 9, "#a5b4fc", "bold").pack(side="left")
        led_menu = tk.OptionMenu(mode_row, self.led_mode, *LED_MODES.keys())
        led_menu.configure(bg="#30394c", fg="white", activebackground="#5365a0",
                           activeforeground="white", relief="flat", highlightthickness=0,
                           font=("Segoe UI", 9), width=48)
        led_menu["menu"].configure(bg="#1c2230", fg="white", activebackground="#5365a0")
        led_menu.pack(side="right", fill="x", expand=True, padx=(12, 0))

        color_row = tk.Frame(lighting, bg="#1c2230")
        color_row.pack(fill="x", pady=(8, 0))
        self.label(color_row, "LED COLOR", 9, "#a5b4fc", "bold").pack(side="left")
        color_menu = tk.OptionMenu(color_row, self.led_color, *LED_COLORS.keys())
        color_menu.configure(bg="#30394c", fg="white", activebackground="#5365a0",
                             activeforeground="white", relief="flat", highlightthickness=0,
                             font=("Segoe UI", 9), width=48)
        color_menu["menu"].configure(bg="#1c2230", fg="white", activebackground="#5365a0")
        color_menu.pack(side="right", fill="x", expand=True, padx=(12, 0))

        protocol_row = tk.Frame(lighting, bg="#1c2230")
        protocol_row.pack(fill="x", pady=(8, 0))
        self.label(protocol_row, "LED COMMAND", 9, "#a5b4fc", "bold").pack(side="left")
        protocol_menu = tk.OptionMenu(protocol_row, self.led_protocol, *LED_PROTOCOLS.keys())
        protocol_menu.configure(bg="#30394c", fg="white", activebackground="#5365a0",
                                activeforeground="white", relief="flat", highlightthickness=0,
                                font=("Segoe UI", 9), width=48)
        protocol_menu["menu"].configure(bg="#1c2230", fg="white", activebackground="#5365a0")
        protocol_menu.pack(side="right", fill="x", expand=True, padx=(12, 0))
        self.label(lighting, "Mode names vary by firmware. Try one command format at a time; color is ignored by mode-only.",
                   8, "#9ca3af").pack(anchor="w", pady=(6, 0))

        bottom = tk.Frame(self.root, bg="#10131a")
        bottom.pack(fill="x", padx=28, pady=16)
        tk.Button(bottom, text="Program Keys", command=self.save_and_program,
                  font=("Segoe UI", 10, "bold"), bg="#635bdb", fg="white",
                  activebackground="#7770ef", relief="flat", cursor="hand2",
                  padx=22, pady=11).pack(side="right")
        self.label(bottom, "No background app or startup task required", 9, "#86efac").pack(
            side="left", pady=10)
        self.root.bind("<Control-s>", lambda _event: self.save_and_program())

    def browse(self, entry):
        path = filedialog.askopenfilename(
            title="Choose an application or shortcut",
            filetypes=[("Applications and shortcuts", "*.exe *.lnk *.bat *.cmd *.url"),
                       ("All files", "*.*")]
        )
        if path:
            entry.delete(0, "end")
            entry.insert(0, path)

    def read_fields(self):
        return [
            {"name": name.get().strip() or f"Button {i + 1}", "path": path.get().strip()}
            for i, (name, path) in enumerate(self.fields)
        ]

    def save_and_program(self):
        self.items = self.read_fields()
        try:
            CONFIG.parent.mkdir(parents=True, exist_ok=True)
            CONFIG.write_text(json.dumps({
                "buttons": self.items,
                "led_mode": self.led_mode.get(),
                "led_color": self.led_color.get(),
                "led_protocol": self.led_protocol.get(),
            }, indent=2), encoding="utf-8")
            self.update_tiles()
            create_windows_shortcuts(self.items)
        except Exception as exc:
            messagebox.showerror("MacroKey", f"Could not create Windows launch shortcuts:\n{exc}")
            self.set_status("Windows shortcut setup failed", False)
            return

        def worker():
            connected, detail = self.pad.connect()
            programmed = self.pad.program_launch_keys(
                LED_MODES[self.led_mode.get()],
                LED_COLORS[self.led_color.get()],
                LED_PROTOCOLS[self.led_protocol.get()]
            ) if connected else False

            def finish():
                if connected and programmed:
                    self.set_status("Ready · close MacroKey; the keys will keep working", True)
                    messagebox.showinfo(
                        "MacroKey",
                        "Windows launch shortcuts created and keypad programmed.\n\n"
                        "You can now close MacroKey. It does not need to run in the background."
                    )
                elif connected:
                    self.set_status("Windows shortcuts created, but keypad programming failed", False)
                    messagebox.showwarning(
                        "MacroKey",
                        "Windows shortcuts were created, but the keypad could not be programmed.\n"
                        "Check that this is the supported keypad and try again."
                    )
                else:
                    self.set_status(f"Windows shortcuts created · {detail}", False)
                    messagebox.showwarning(
                        "MacroKey",
                        "Windows shortcuts were created, but the keypad was not detected.\n"
                        "Reconnect the keypad and click Program Keys again."
                    )
            self.root.after(0, finish)

        threading.Thread(target=worker, daemon=True).start()

    def update_tiles(self):
        for i, button in enumerate(self.tiles):
            configured = bool(self.items[i]["path"])
            button.configure(
                text=f"{i + 1}\n\n{self.items[i]['name'] if configured else 'Not configured'}",
                bg="#5149bd" if configured else "#30394c"
            )

    def set_status(self, text, good):
        self.status.set(text)
        self.status_label.configure(fg="#86efac" if good else "#fbbf24")

    def launch(self, index):
        self.items = self.read_fields()
        target = self.items[index]["path"]
        if not target:
            messagebox.showwarning("MacroKey", f"Choose an application for Button {index + 1} first.")
            return
        if not Path(target).exists():
            messagebox.showerror("MacroKey", f"Cannot find this file:\n{target}")
            return
        try:
            launch_target(target)
        except OSError as exc:
            messagebox.showerror("MacroKey", f"Could not launch app:\n{exc}")

    def close(self):
        self.pad.close()
        self.root.destroy()


if __name__ == "__main__":
    if sys.platform != "win32":
        raise SystemExit("MacroKey is designed for Windows.")
    root = tk.Tk()
    MacroKeyApp(root)
    root.mainloop()
