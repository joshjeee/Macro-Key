import json, os, subprocess, tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox

APP = "MacroKey"
CONFIG = Path(os.environ.get("APPDATA", Path.home())) / APP / "settings.json"
DEFAULTS = [{"name": f"Button {i+1}", "path": ""} for i in range(3)]

def load_settings():
    try:
        data = json.loads(CONFIG.read_text(encoding="utf-8"))
        items = data.get("buttons", [])
        return [{"name": str(items[i].get("name", DEFAULTS[i]["name"])),
                 "path": str(items[i].get("path", ""))}
                if i < len(items) and isinstance(items[i], dict) else DEFAULTS[i].copy()
                for i in range(3)]
    except (OSError, ValueError, TypeError):
        return [x.copy() for x in DEFAULTS]

class MacroKeyApp:
    def __init__(self, root):
        self.root = root
        self.root.title("MacroKey")
        self.root.geometry("700x540")
        self.root.minsize(620, 480)
        self.root.configure(bg="#10131a")
        self.items = load_settings()
        self.fields = []
        self.tiles = []
        self.build()
        self.update_tiles()

    def label(self, parent, text, size=10, color="#e5e7eb", weight="normal"):
        return tk.Label(parent, text=text, font=("Segoe UI", size, weight),
                        fg=color, bg=parent.cget("bg"))

    def build(self):
        top = tk.Frame(self.root, bg="#10131a")
        top.pack(fill="x", padx=28, pady=(24, 8))
        self.label(top, "MACROKEY", 22, "#ffffff", "bold").pack(anchor="w")
        self.label(top, "A simple launcher for your 3-key macro pad", 10, "#9ca3af").pack(anchor="w", pady=(3, 0))

        self.label(self.root, "QUICK LAUNCH", 10, "#a5b4fc", "bold").pack(anchor="w", padx=28, pady=(22, 10))
        grid = tk.Frame(self.root, bg="#10131a")
        grid.pack(fill="x", padx=28)
        for i in range(3):
            card = tk.Frame(grid, bg="#1c2230", padx=10, pady=10)
            card.pack(side="left", fill="both", expand=True, padx=(0 if i == 0 else 9, 0))
            b = tk.Button(card, text="", command=lambda n=i: self.launch(n),
                          font=("Segoe UI", 13, "bold"), fg="white", bg="#30394c",
                          activebackground="#5365a0", activeforeground="white",
                          relief="flat", cursor="hand2", height=5, wraplength=150)
            b.pack(fill="both", expand=True)
            self.tiles.append(b)

        self.label(self.root, "CONFIGURE BUTTONS", 10, "#a5b4fc", "bold").pack(anchor="w", padx=28, pady=(28, 10))
        area = tk.Frame(self.root, bg="#10131a")
        area.pack(fill="x", padx=28)
        for i in range(3):
            row = tk.Frame(area, bg="#10131a")
            row.pack(fill="x", pady=6)
            name = tk.Entry(row, width=16, font=("Segoe UI", 10), relief="flat",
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
        bottom.pack(fill="x", padx=28, pady=24)
        tk.Button(bottom, text="Save settings", command=self.save,
                  font=("Segoe UI", 10, "bold"), bg="#635bdb", fg="white",
                  activebackground="#7770ef", relief="flat", cursor="hand2",
                  padx=20, pady=10).pack(side="right")
        self.label(bottom, "Settings are saved locally on this computer.", 9, "#788397").pack(side="left", pady=10)
        self.root.bind("<Control-s>", lambda _e: self.save())

    def browse(self, entry):
        p = filedialog.askopenfilename(title="Choose an app or shortcut",
            filetypes=[("Applications and shortcuts", "*.exe *.lnk *.bat *.cmd *.url"),
                       ("All files", "*.*")])
        if p:
            entry.delete(0, "end")
            entry.insert(0, p)

    def save(self, quiet=False):
        self.items = [{"name": n.get().strip() or f"Button {i+1}", "path": p.get().strip()}
                      for i, (n, p) in enumerate(self.fields)]
        try:
            CONFIG.parent.mkdir(parents=True, exist_ok=True)
            CONFIG.write_text(json.dumps({"buttons": self.items}, indent=2), encoding="utf-8")
            self.update_tiles()
            if not quiet:
                messagebox.showinfo("MacroKey", "Your button settings have been saved.")
        except OSError as e:
            messagebox.showerror("MacroKey", f"Could not save settings:\n{e}")

    def update_tiles(self):
        for i, b in enumerate(self.tiles):
            configured = bool(self.items[i]["path"])
            b.configure(text=f"{i+1}\n\n{self.items[i]['name'] if configured else 'Not configured'}",
                        bg="#5149bd" if configured else "#30394c")

    def launch(self, i):
        self.save(quiet=True)
        target = self.items[i]["path"]
        if not target:
            messagebox.showwarning("MacroKey", "Choose an application for this button first.")
            return
        if not Path(target).exists():
            messagebox.showerror("MacroKey", f"Cannot find this file:\n{target}")
            return
        try:
            os.startfile(target)
        except AttributeError:
            try:
                subprocess.Popen([target], shell=False)
            except OSError as e:
                messagebox.showerror("MacroKey", str(e))
        except OSError as e:
            messagebox.showerror("MacroKey", f"Could not launch app:\n{e}")

if __name__ == "__main__":
    root = tk.Tk()
    MacroKeyApp(root)
    root.mainloop()
