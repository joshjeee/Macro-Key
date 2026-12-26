import json, os, subprocess, tkinter as tk, threading, time, sys
from pathlib import Path
from tkinter import filedialog, messagebox

try:
    import hid
except ImportError:
    hid = None
try:
    import keyboard
except ImportError:
    keyboard = None

APP = "MacroKey"
CONFIG = Path(os.environ.get("APPDATA", Path.home())) / APP / "settings.json"
STARTUP = Path(os.environ.get("APPDATA", Path.home())) / r"Microsoft\\Windows\\Start Menu\\Programs\\Startup"
STARTUP_SCRIPT = STARTUP / "MacroKey Background.vbs"
VID, PID = 0x1189, 0x8890
REPORT_ID = 0x03
ACTION_IDS = (1, 2, 3)
TRIGGER_CODES = (104, 105, 106)
TRIGGER_MODIFIERS = 0x07
DEFAULTS = [{"name": f"Button {i+1}", "path": ""} for i in range(3)]

def load_settings():
    try:
        items = json.loads(CONFIG.read_text(encoding="utf-8")).get("buttons", [])
        return [{"name": str(items[i].get("name", DEFAULTS[i]["name"])),
                 "path": str(items[i].get("path", ""))}
                if i < len(items) and isinstance(items[i], dict) else DEFAULTS[i].copy()
                for i in range(3)]
    except (OSError, ValueError, TypeError):
        return [x.copy() for x in DEFAULTS]

def launch_target(target):
    if target and Path(target).exists():
        try:
            os.startfile(target)
        except AttributeError:
            subprocess.Popen([target], shell=False)

def run_background():
    if not keyboard:
        return 2
    items = load_settings()
    for i, item in enumerate(items):
        combo = f"ctrl+alt+shift+f{13+i}"
        keyboard.add_hotkey(combo, lambda p=item["path"]: launch_target(p), suppress=True)
    keyboard.wait()
    return 0

def enable_startup():
    STARTUP.mkdir(parents=True, exist_ok=True)
    executable = sys.executable if getattr(sys, "frozen", False) else str(Path(__file__).resolve())
    if getattr(sys, "frozen", False):
        command = f'"{executable}" --background'
    else:
        command = f'"{executable}" "{Path(__file__).resolve()}" --background'
    # VBScript starts the listener without displaying a console window.
    vbs = 'Set shell = CreateObject("WScript.Shell")\\nshell.Run "' + command.replace('"', '""') + '", 0, False\\n'
    STARTUP_SCRIPT.write_text(vbs, encoding="utf-8")
    flags = getattr(subprocess, "DETACHED_PROCESS", 0x00000008) | getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)
    subprocess.Popen([executable, "--background"] if getattr(sys, "frozen", False)
                     else [executable, str(Path(__file__).resolve()), "--background"],
                     creationflags=flags, close_fds=True)

class MacroPad:
    def __init__(self):
        self.dev = None
        self.mode = None

    def connect(self):
        if not hid:
            return False, "hidapi is not installed"
        try:
            devices = hid.enumerate(VID, PID)
            if not devices:
                return False, "Macro pad not found (VID 1189 / PID 8890)"
            chosen = next((d for d in devices if d.get("interface_number") == 1),
                          next((d for d in devices if "mi_01" in str(d.get("path", "")).lower()), devices[0]))
            self.dev = hid.device()
            self.dev.open_path(chosen["path"])
            self.dev.set_nonblocking(1)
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

    def program_launch_keys(self):
        if not self.dev and not self.connect()[0]:
            return False
        ok = True
        for action, code in zip(ACTION_IDS, TRIGGER_CODES):
            ok = self.write([action, 1, 1, 0, TRIGGER_MODIFIERS, 0]) and ok
            ok = self.write([action, 1, 1, 1, TRIGGER_MODIFIERS, code]) and ok
            time.sleep(0.025)
        ok = self.write([0xAA, 0xAA]) and ok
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
        self.root.geometry("720x590")
        self.root.minsize(650, 540)
        self.root.configure(bg="#10131a")
        self.items = load_settings()
        self.fields, self.tiles, self.hotkeys = [], [], []
        self.pad = MacroPad()
        self.status = tk.StringVar(value="Checking for macro pad…")
        self.build()
        self.update_tiles()
        self.root.protocol("WM_DELETE_WINDOW", self.close)
        self.root.after(250, self.detect_and_program)
        self.root.after(500, self.register_hotkeys)

    def label(self, parent, text, size=10, color="#e5e7eb", weight="normal"):
        return tk.Label(parent, text=text, font=("Segoe UI", size, weight),
                        fg=color, bg=parent.cget("bg"))

    def build(self):
        top = tk.Frame(self.root, bg="#10131a")
        top.pack(fill="x", padx=28, pady=(22, 8))
        self.label(top, "MACROKEY", 22, "#ffffff", "bold").pack(anchor="w")
        self.label(top, "Three-key app launcher", 10, "#9ca3af").pack(anchor="w", pady=(3, 0))
        statusrow = tk.Frame(self.root, bg="#1c2230", padx=14, pady=10)
        statusrow.pack(fill="x", padx=28, pady=(14, 18))
        self.status_label = tk.Label(statusrow, textvariable=self.status, font=("Segoe UI", 9),
                                     fg="#fbbf24", bg="#1c2230", anchor="w")
        self.status_label.pack(side="left", fill="x", expand=True)
        tk.Button(statusrow, text="Connect / Program", command=self.detect_and_program,
                  font=("Segoe UI", 9, "bold"), bg="#30394c", fg="white",
                  activebackground="#5365a0", relief="flat", cursor="hand2",
                  padx=12, pady=6).pack(side="right")
        self.label(self.root, "QUICK LAUNCH  ·  ALSO WORKS WITH THE PHYSICAL KEYS", 10,
                   "#a5b4fc", "bold").pack(anchor="w", padx=28, pady=(4, 10))
        grid = tk.Frame(self.root, bg="#10131a")
        grid.pack(fill="x", padx=28)
        for i in range(3):
            card = tk.Frame(grid, bg="#1c2230", padx=10, pady=10)
            card.pack(side="left", fill="both", expand=True, padx=(0 if i == 0 else 9, 0))
            b = tk.Button(card, text="", command=lambda n=i: self.launch(n),
                          font=("Segoe UI", 13, "bold"), fg="white", bg="#30394c",
                          activebackground="#5365a0", activeforeground="white",
                          relief="flat", cursor="hand2", height=4, wraplength=150)
            b.pack(fill="both", expand=True)
            self.tiles.append(b)
        self.label(self.root, "CONFIGURE YOUR THREE KEYS", 10, "#a5b4fc", "bold").pack(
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
        bottom = tk.Frame(self.root, bg="#10131a")
        bottom.pack(fill="x", padx=28, pady=22)
        tk.Button(bottom, text="Enable background + Windows startup",
                  command=self.background_startup, font=("Segoe UI", 9, "bold"),
                  bg="#26734d", fg="white", activebackground="#329565",
                  relief="flat", cursor="hand2", padx=12, pady=10).pack(side="left")
        tk.Button(bottom, text="Save & program keypad", command=self.save,
                  font=("Segoe UI", 10, "bold"), bg="#635bdb", fg="white",
                  activebackground="#7770ef", relief="flat", cursor="hand2",
                  padx=18, pady=10).pack(side="right")
        self.label(bottom, "F13 / F14 / F15", 9, "#788397").pack(side="left", padx=10, pady=10)
        self.root.bind("<Control-s>", lambda _e: self.save())

    def browse(self, entry):
        p = filedialog.askopenfilename(title="Choose an app or shortcut",
            filetypes=[("Applications and shortcuts", "*.exe *.lnk *.bat *.cmd *.url"),
                       ("All files", "*.*")])
        if p:
            entry.delete(0, "end")
            entry.insert(0, p)

    def read_fields(self):
        return [{"name": n.get().strip() or f"Button {i+1}", "path": p.get().strip()}
                for i, (n, p) in enumerate(self.fields)]

    def save(self, quiet=False):
        self.items = self.read_fields()
        try:
            CONFIG.parent.mkdir(parents=True, exist_ok=True)
            CONFIG.write_text(json.dumps({"buttons": self.items}, indent=2), encoding="utf-8")
            self.update_tiles()
            self.register_hotkeys()
            if self.pad.dev:
                programmed = self.pad.program_launch_keys()
                self.set_status("Settings saved · keypad programmed" if programmed else
                                "Settings saved · keypad programming failed", programmed)
            else:
                self.set_status("Settings saved · connect the supported keypad to program it", False)
            if not quiet:
                messagebox.showinfo("MacroKey", "Settings saved.")
        except OSError as e:
            messagebox.showerror("MacroKey", f"Could not save settings:\n{e}")

    def background_startup(self):
        try:
            self.save(quiet=True)
            enable_startup()
            messagebox.showinfo("MacroKey", "Background mode is running. MacroKey will also start automatically when you sign in to Windows. You can now close this window; the hotkey listener will keep running in the background.")
        except Exception as exc:
            messagebox.showerror("MacroKey", f"Could not enable background mode:\n{exc}")

    def update_tiles(self):
        for i, b in enumerate(self.tiles):
            configured = bool(self.items[i]["path"])
            b.configure(text=f"{i+1}\n\n{self.items[i]['name'] if configured else 'Not configured'}",
                        bg="#5149bd" if configured else "#30394c")

    def set_status(self, text, good):
        self.status.set(text)
        self.status_label.configure(fg="#86efac" if good else "#fbbf24")

    def detect_and_program(self):
        def worker():
            ok, msg = self.pad.connect()
            if ok:
                programmed = self.pad.program_launch_keys()
                msg = "Macro pad connected · physical keys programmed" if programmed else "Pad detected, but programming failed"
            self.root.after(0, lambda: self.set_status(msg, ok and "programmed" in msg))
        threading.Thread(target=worker, daemon=True).start()

    def register_hotkeys(self):
        if not keyboard:
            self.set_status("Hotkey listener unavailable", False)
            return
        for handle in self.hotkeys:
            try:
                keyboard.remove_hotkey(handle)
            except Exception:
                pass
        self.hotkeys.clear()
        for i in range(3):
            try:
                handle = keyboard.add_hotkey(f"ctrl+alt+shift+f{13+i}",
                    lambda n=i: self.root.after(0, self.launch, n), suppress=True)
                self.hotkeys.append(handle)
            except Exception as exc:
                self.set_status(f"Could not register key {i+1}: {exc}", False)

    def launch(self, i):
        self.items = self.read_fields()
        target = self.items[i]["path"]
        if not target:
            messagebox.showwarning("MacroKey", f"Choose an application for Button {i+1} first.")
            return
        if not Path(target).exists():
            messagebox.showerror("MacroKey", f"Cannot find this file:\n{target}")
            return
        try:
            launch_target(target)
        except OSError as e:
            messagebox.showerror("MacroKey", f"Could not launch app:\n{e}")

    def close(self):
        for handle in self.hotkeys:
            try:
                keyboard.remove_hotkey(handle)
            except Exception:
                pass
        self.pad.close()
        self.root.destroy()

if __name__ == "__main__":
    if "--background" in sys.argv:
        raise SystemExit(run_background())
    root = tk.Tk()
    MacroKeyApp(root)
    root.mainloop()
