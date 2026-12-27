#!/usr/bin/env python3
"""Display Atelier - X11 monitor layout and color controls using xrandr."""

from __future__ import annotations

import argparse
import json
import math
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path
from tkinter import filedialog, messagebox, simpledialog

try:
    import tkinter as tk
    from tkinter import ttk
except ImportError:
    tk = None
    ttk = None

APP_NAME = "Display Atelier"
APP_ID = "display-atelier"
CONFIG_DIR = Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config")) / APP_ID
CONFIG_FILE = CONFIG_DIR / "settings.json"
PRESET_DIR = Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local/share")) / APP_ID / "presets"

ROTATION_LABELS = {
    "Normal": "normal",
    "Esquerda (90°)": "left",
    "Direita (90°)": "right",
    "Invertida (180°)": "inverted",
}
ROTATION_NAMES = {value: key for key, value in ROTATION_LABELS.items()}
REFLECTION_LABELS = {
    "Sem espelhamento": "normal",
    "Espelhar horizontalmente": "y",
    "Espelhar verticalmente": "x",
    "Horizontal + vertical": "xy",
}
REFLECTION_NAMES = {value: key for key, value in REFLECTION_LABELS.items()}

BUILTIN_PRESETS = {
    "Natural": {"brightness": 1.0, "red": 1.0, "green": 1.0, "blue": 1.0},
    "Pouca luz azul": {"brightness": 1.0, "red": 1.0, "green": 0.94, "blue": 0.82},
    "Luz azul reduzida": {"brightness": 1.0, "red": 1.0, "green": 0.88, "blue": 0.65},
    "Luz azul mínima": {"brightness": 1.0, "red": 1.0, "green": 0.78, "blue": 0.38},
    "Quase sem azul": {"brightness": 1.0, "red": 1.0, "green": 0.72, "blue": 0.12},
    "Canal azul desligado": {"brightness": 1.0, "red": 1.0, "green": 0.72, "blue": 0.05},
    "Baixo brilho": {"brightness": 0.55, "red": 1.0, "green": 1.0, "blue": 1.0},
    "Noite": {"brightness": 0.58, "red": 1.0, "green": 0.82, "blue": 0.48},
    "Âmbar": {"brightness": 0.85, "red": 1.0, "green": 0.70, "blue": 0.28},
    "Sépia": {"brightness": 0.80, "red": 1.0, "green": 0.78, "blue": 0.52},
}

BG = "#171717"
SIDEBAR = "#1d1d1d"
PANEL = "#242424"
PANEL2 = "#2c2c2c"
FG = "#eeeeee"
MUTED = "#a0a0a0"
ACCENT = "#d5d5d5"
BORDER = "#3a3a3a"
GREEN = "#a8c6ad"
RED = "#d49a9a"


def xrandr(args: list[str]) -> subprocess.CompletedProcess:
    if not shutil.which("xrandr"):
        raise RuntimeError("xrandr não foi encontrado. Instale xorg-xrandr.")
    return subprocess.run(["xrandr", *args], text=True, capture_output=True)


def parse_monitors() -> dict[str, dict]:
    result = xrandr(["--query"])
    if result.returncode:
        raise RuntimeError(result.stderr.strip() or "Falha ao consultar os monitores.")
    monitors: dict[str, dict] = {}
    current = None
    for line in result.stdout.splitlines():
        match = re.match(r"^(\S+)\s+(connected|disconnected)(?:\s+(.*))?$", line)
        if match:
            name, state, tail = match.groups()
            if state == "connected":
                tail = tail or ""
                geometry = re.search(r"(\d+x\d+[+-]\d+[+-]\d+)", tail)
                rotation = re.search(r"\((normal|left|right|inverted)\s+\(", tail)
                monitors[name] = {
                    "modes": [],
                    "mode": geometry.group(1).split("+")[0] if geometry else None,
                    "rotation": rotation.group(1) if rotation else "normal",
                }
                current = name
            else:
                current = None
            continue
        if current:
            mode_match = re.match(r"^\s+(\d+x\d+)\s+(.+)$", line)
            if mode_match:
                mode = mode_match.group(1)
                if mode not in monitors[current]["modes"]:
                    monitors[current]["modes"].append(mode)
    return monitors


def apply_display(output: str, mode: str, rotation: str, reflection: str) -> None:
    args = ["--output", output]
    if mode:
        args += ["--mode", mode]
    args += ["--rotate", rotation, "--reflect", reflection]
    result = xrandr(args)
    if result.returncode:
        raise RuntimeError(result.stderr.strip() or "Não foi possível aplicar o modo do monitor.")


def capture_live_state(output: str) -> dict:
    """Capture the currently active XRandR geometry and color values for rollback."""
    result = xrandr(["--verbose"])
    if result.returncode:
        raise RuntimeError(result.stderr.strip() or "Não foi possível ler o estado atual do monitor.")
    lines = result.stdout.splitlines()
    start = None
    for index, line in enumerate(lines):
        if re.match(rf"^{re.escape(output)}\s+connected\b", line):
            start = index
            break
    if start is None:
        raise RuntimeError(f"O monitor {output} não foi encontrado no XRandR.")
    section = [lines[start]]
    for line in lines[start + 1:]:
        if re.match(r"^\S+\s+(?:connected|disconnected)\b", line):
            break
        section.append(line)
    header = section[0]
    mode_match = re.search(r"(\d+x\d+)\+[-+]?\d+\+[-+]?\d+", header)
    rotation_match = re.search(r"\((normal|left|right|inverted)\b", header)
    brightness = 1.0
    red = green = blue = 1.0
    for line in section[1:]:
        match = re.match(r"\s*Brightness:\s*([0-9.eE+-]+)", line)
        if match:
            brightness = float(match.group(1))
        match = re.match(r"\s*Gamma:\s*([0-9.eE+-]+):([0-9.eE+-]+):([0-9.eE+-]+)", line)
        if match:
            red, green, blue = (float(value) for value in match.groups())
    if not all(math.isfinite(value) and value > 0 for value in (brightness, red, green, blue)):
        raise RuntimeError("O XRandR retornou valores de cor inválidos; não é seguro criar um ponto de restauração.")
    return {
        "output": output,
        "mode": mode_match.group(1) if mode_match else None,
        "rotation": rotation_match.group(1) if rotation_match else "normal",
        # XRandR's verbose header does not expose reflection as a simple field.
        # Keep the application's last known reflection for reliable rollback.
        "reflection": "normal",
        "brightness": brightness, "red": red, "green": green, "blue": blue,
    }


def apply_color(output: str, brightness: float, red: float, green: float, blue: float) -> None:
    vals = (brightness, red, green, blue)
    if any(not math.isfinite(v) for v in vals):
        raise ValueError("Os valores de brilho e gamma precisam ser números finitos.")
    if not 0.0 < brightness <= 2.0:
        raise ValueError("O brilho digital precisa ser maior que zero e no máximo 2.")
    if any(not 0.0 < v <= 2.0 for v in (red, green, blue)):
        raise ValueError("Os fatores gamma RGB precisam ser maiores que zero e no máximo 2. O XRandR não aceita gamma igual a zero.")
    result = xrandr([
        "--output", output, "--brightness", f"{brightness:.3f}",
        "--gamma", f"{red:.3f}:{green:.3f}:{blue:.3f}",
    ])
    if result.returncode:
        raise RuntimeError(result.stderr.strip() or "Falha ao aplicar os ajustes de cor.")


def save_json(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def load_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def default_state() -> dict:
    return {
        "output": None, "mode": None, "rotation": "normal", "reflection": "normal",
        "brightness": 1.0, "red": 1.0, "green": 1.0, "blue": 1.0,
    }


class DisplayAtelier:
    def __init__(self, root: tk.Tk):
        self.root = root
        self.root.title(APP_NAME)
        self.root.geometry("900x720")
        self.root.minsize(560, 420)
        self.root.configure(bg=BG)
        self._build_menu()
        try:
            icon_path = Path(__file__).with_name("display-atelier.xbm")
            self.root.iconbitmap(f"@{icon_path}")
        except tk.TclError:
            pass
        self.monitors = parse_monitors()
        if not self.monitors:
            raise RuntimeError("Nenhum monitor conectado foi encontrado pelo XRandR.")
        self.applied_geometry = {
            name: {"mode": info.get("mode"), "rotation": info.get("rotation", "normal"), "reflection": "normal"}
            for name, info in self.monitors.items()
        }
        self.state = default_state()
        saved_monitor = {}
        saved_color = {}
        try:
            saved = load_json(CONFIG_FILE)
            saved_monitor = saved.get("monitor", {})
            saved_color = saved.get("color", saved)
            self.state["output"] = saved_monitor.get("output", saved.get("output"))
            saved_output = saved_monitor.get("output", saved.get("output"))
            if saved_output in self.applied_geometry:
                self.applied_geometry[saved_output] = {
                    "mode": saved_monitor.get("mode", self.applied_geometry[saved_output]["mode"]),
                    "rotation": saved_monitor.get("rotation", self.applied_geometry[saved_output]["rotation"]),
                    "reflection": saved_monitor.get("reflection", "normal"),
                }
        except (OSError, ValueError, TypeError, AttributeError):
            pass
        self.output = self.state.get("output")
        if self.output not in self.monitors:
            self.output = next(iter(self.monitors))
        self.vars = {
            "brightness": tk.DoubleVar(value=float(saved_color.get("brightness", 1.0))),
            "red": tk.DoubleVar(value=float(saved_color.get("red", 1.0))),
            "green": tk.DoubleVar(value=float(saved_color.get("green", 1.0))),
            "blue": tk.DoubleVar(value=float(saved_color.get("blue", 1.0))),
        }
        info = self.monitors[self.output]
        # Show the live mode detected from XRandR; loading the app never changes resolution silently.
        self.mode_var = tk.StringVar(value=info["mode"] or (info["modes"][0] if info["modes"] else ""))
        self.rotation_var = tk.StringVar(value=ROTATION_NAMES.get(info["rotation"], "Normal"))
        self.reflect_var = tk.StringVar(value=REFLECTION_NAMES.get(saved_monitor.get("reflection", "normal"), "Sem espelhamento"))
        self.output_var = tk.StringVar(value=self.output)
        self.status_var = tk.StringVar(value="Pronto • alterações são aplicadas diretamente pelo XRandR.")
        self.preset_var = tk.StringVar(value="Selecione um preset")
        self._build()
        self._refresh_mode_values()
        # Restore the last saved values into the controls, but never change the
        # display silently at startup. Geometry/color changes require timed consent.
        if saved_monitor or saved_color:
            try:
                saved_profile = saved if saved.get("format") == "display-atelier-preset" else {
                    "format": "display-atelier-preset", "version": 2,
                    "name": "Configuração anterior",
                    "monitor": {
                        "output": saved_monitor.get("output", self.output),
                        "mode": saved_monitor.get("mode", self.mode_var.get()),
                        "rotation": saved_monitor.get("rotation", self.monitors[self.output]["rotation"]),
                        "reflection": saved_monitor.get("reflection", "normal"),
                    },
                    "color": {key: saved_color.get(key, 1.0) for key in ("brightness", "red", "green", "blue")},
                }
                saved_target = saved_profile.get("monitor", {})
                if saved_target.get("output") in self.monitors:
                    self.output = saved_target["output"]
                    self.output_var.set(self.output)
                self._refresh_mode_values()
                if saved_target.get("mode") in self.monitors[self.output]["modes"]:
                    self.mode_var.set(saved_target["mode"])
                self.rotation_var.set(ROTATION_NAMES.get(saved_target.get("rotation", "normal"), "Normal"))
                self.reflect_var.set(REFLECTION_NAMES.get(saved_target.get("reflection", "normal"), "Sem espelhamento"))
                saved_rgb = saved_profile.get("color", {})
                for key, var in self.vars.items():
                    value = float(saved_rgb.get(key, 1.0))
                    if math.isfinite(value):
                        var.set(max(0.05, min(1.0 if key == "brightness" else 1.5, value)))
                saved_color_preset = saved_profile.get("color_preset")
                if saved_color_preset == "Ajuste manual" or saved_color_preset in getattr(self, "_color_preset_entries", {}):
                    self.color_preset_var.set(saved_color_preset)
                    self.last_applied_color_preset = saved_color_preset
                self.monitor_hint.configure(text=self._monitor_hint())
                self.status_var.set("Último perfil carregado nos controles. Aplique para alterar a tela.")
            except (ValueError, RuntimeError, tk.TclError, TypeError) as exc:
                self.status_var.set(f"Não foi possível carregar os valores salvos: {exc}")
        self.root.protocol("WM_DELETE_WINDOW", self.close)
        self.root.bind("<Control-s>", lambda _e: self.save_current())
        self.root.bind("<Control-o>", lambda _e: self.load_preset())
        self.root.bind("<Control-Shift-S>", lambda _e: self.export_preset())
        self.root.bind("<Escape>", lambda _e: self.close())

    def _build_menu(self):
        # Familiar desktop menus improve discoverability and retain a restrained
        # Windows 95/98 utility-app convention.
        menu_bar = tk.Menu(self.root, tearoff=False)
        file_menu = tk.Menu(menu_bar, tearoff=False)
        file_menu.add_command(label="Importar perfil…", accelerator="Ctrl+O", command=self.load_preset)
        file_menu.add_command(label="Salvar perfil como…", accelerator="Ctrl+Shift+S", command=self.export_preset)
        file_menu.add_command(label="Salvar configuração atual", accelerator="Ctrl+S", command=self.save_current)
        file_menu.add_separator()
        file_menu.add_command(label="Sair", accelerator="Esc", command=self.close)
        menu_bar.add_cascade(label="Arquivo", menu=file_menu)

        display_menu = tk.Menu(menu_bar, tearoff=False)
        display_menu.add_command(label="Atualizar monitores", command=self.refresh_monitors)
        display_menu.add_command(label="Aplicar geometria…", command=self.apply_geometry)
        display_menu.add_command(label="Aplicar perfil completo…",
                                 command=lambda: self.apply_profile(self.current_profile()))
        menu_bar.add_cascade(label="Monitor", menu=display_menu)

        help_menu = tk.Menu(menu_bar, tearoff=False)
        help_menu.add_command(label="Sobre o Display Atelier", command=self.show_about)
        menu_bar.add_cascade(label="Ajuda", menu=help_menu)
        self.root.configure(menu=menu_bar)

    def _build(self):
        style = ttk.Style()
        style.theme_use("clam")
        style.configure("TNotebook", background=BG, borderwidth=0)
        style.configure("TNotebook.Tab", background=PANEL2, foreground=MUTED, padding=(18, 9), borderwidth=0)
        style.map("TNotebook.Tab", background=[("selected", "#454545")], foreground=[("selected", FG)])
        style.configure("TCombobox", fieldbackground=PANEL2, background=PANEL2, foreground=FG,
                        arrowcolor=FG, bordercolor=BORDER, padding=6)
        style.map("TCombobox", fieldbackground=[("readonly", PANEL2)], foreground=[("readonly", FG)])
        # Keep button geometry invariant across normal/hover/pressed states.
        # Changing relief while ttk is laying out packed siblings can cause
        # visible width changes and make a button appear to jump sideways.
        style.configure("TButton", background=PANEL2, foreground=FG, bordercolor=BORDER,
                        borderwidth=2, relief="raised", padding=(12, 8), focusthickness=1,
                        focuscolor=ACCENT)
        style.map("TButton", background=[("active", "#4a4a4a"), ("pressed", "#555555")],
                  foreground=[("disabled", MUTED), ("!disabled", FG)])
        style.configure("Accent.TButton", background="#dedede", foreground="#171717",
                        borderwidth=2, relief="raised", padding=(13, 8), bordercolor="#dedede")
        style.map("Accent.TButton", background=[("active", "#ffffff"), ("pressed", "#c8c8c8")],
                  foreground=[("!disabled", "#111111")])
        style.configure("Horizontal.TScale", background=PANEL, troughcolor="#4a4a4a", sliderthickness=18)
        style.configure("TLabel", background=PANEL, foreground=FG)
        style.configure("Muted.TLabel", background=PANEL, foreground=MUTED)

        # Conteúdo rolável: evita que controles fiquem inacessíveis em telas menores.
        shell = tk.Frame(self.root, bg=BG)
        shell.pack(fill="both", expand=True)
        self.canvas = tk.Canvas(shell, bg=BG, highlightthickness=0, borderwidth=0)
        scrollbar = ttk.Scrollbar(shell, orient="vertical", command=self.canvas.yview)
        self.canvas.configure(yscrollcommand=scrollbar.set)
        scrollbar.pack(side="right", fill="y")
        self.canvas.pack(side="left", fill="both", expand=True)
        self.content = tk.Frame(self.canvas, bg=BG)
        self.content_window = self.canvas.create_window((0, 0), window=self.content, anchor="nw")
        self.content.bind("<Configure>", self._update_scroll_region)
        self.canvas.bind("<Configure>", self._resize_content)
        self.canvas.bind_all("<MouseWheel>", self._on_mousewheel)
        self.canvas.bind_all("<Button-4>", lambda _e: self.canvas.yview_scroll(-3, "units"))
        self.canvas.bind_all("<Button-5>", lambda _e: self.canvas.yview_scroll(3, "units"))

        header = tk.Frame(self.content, bg=BG)
        header.pack(fill="x", padx=26, pady=(20, 14))
        brand = tk.Frame(header, bg=BG)
        brand.pack(side="left")
        tk.Label(brand, text="◧", bg=BG, fg=FG, font=("Sans", 27, "bold")).pack(side="left", padx=(0, 12))
        titlebox = tk.Frame(brand, bg=BG)
        titlebox.pack(side="left")
        tk.Label(titlebox, text="DISPLAY ATELIER", bg=BG, fg=FG,
                 font=("Sans", 16, "bold")).pack(anchor="w")
        tk.Label(titlebox, text="MONITOR CONTROL CENTER  /  X11", bg=BG, fg=MUTED,
                 font=("Sans", 8, "bold")).pack(anchor="w", pady=(3, 0))
        ttk.Button(header, text="↻  Atualizar monitores", command=self.refresh_monitors).pack(side="right", pady=5)

        monitor_card = self._card(self.content)
        monitor_card.pack(fill="x", padx=26, pady=(0, 12))
        line = tk.Frame(monitor_card, bg=PANEL)
        line.pack(fill="x", padx=16, pady=14)
        self._label(line, "TELA ATIVA").pack(side="left", padx=(0, 12))
        self.output_box = ttk.Combobox(line, textvariable=self.output_var,
                                       values=list(self.monitors), state="readonly", width=18)
        self.output_box.pack(side="left")
        self.output_box.bind("<<ComboboxSelected>>", self.on_output_change)
        self.monitor_hint = tk.Label(line, text=self._monitor_hint(), bg=PANEL, fg=MUTED,
                                     font=("Sans", 9))
        self.monitor_hint.pack(side="left", padx=14)

        self._build_unified_presets()

        self.notebook = ttk.Notebook(self.content)
        self.notebook.pack(fill="both", expand=True, padx=26, pady=(0, 10))
        self.display_tab = tk.Frame(self.notebook, bg=BG)
        self.color_tab = tk.Frame(self.notebook, bg=BG)
        self.notebook.add(self.display_tab, text="  Monitor  ")
        self.notebook.add(self.color_tab, text="  Cor e filtros  ")
        self._build_display_tab()
        self._build_color_tab()

        footer = tk.Frame(self.content, bg=BG)
        footer.pack(fill="x", padx=26, pady=(0, 8))
        ttk.Button(footer, text="Aplicar perfil completo", style="Accent.TButton",
                   command=lambda: self.apply_profile(self.current_profile())).pack(side="right", padx=(8, 0))
        ttk.Button(footer, text="Salvar configuração", command=self.save_current).pack(side="right")
        tk.Label(self.content, textvariable=self.status_var, bg=BG, fg=MUTED,
                 anchor="w", font=("Sans", 8)).pack(fill="x", padx=28, pady=(0, 14))

    def _update_scroll_region(self, _event=None):
        self.canvas.configure(scrollregion=self.canvas.bbox("all"))

    def _resize_content(self, event):
        self.canvas.itemconfigure(self.content_window, width=event.width)

    def _on_mousewheel(self, event):
        if getattr(event, "delta", 0):
            self.canvas.yview_scroll(int(-event.delta / 120), "units")

    def _build_unified_presets(self):
        card = self._card(self.content)
        card.pack(fill="x", padx=26, pady=(0, 12))
        self._section_title(card, "Perfis completos", "Um único arquivo reúne resolução, orientação, reflexão, brilho e cores RGB.")
        row = tk.Frame(card, bg=PANEL)
        row.pack(fill="x", padx=16, pady=(0, 15))
        self.preset_box = ttk.Combobox(row, textvariable=self.preset_var, state="readonly",
                                       values=self.list_saved_presets())
        self.preset_box.pack(fill="x", pady=(0, 8))
        actions = tk.Frame(row, bg=PANEL)
        actions.pack(fill="x")
        preset_actions = (("Carregar", self.load_selected_preset),
                          ("Importar…", self.load_preset),
                          ("Salvar como…", self.export_preset),
                          ("Excluir", self.delete_preset))
        for column, (label, command) in enumerate(preset_actions):
            actions.grid_columnconfigure(column, weight=1, uniform="preset-actions")
            ttk.Button(actions, text=label, command=command, width=14).grid(
                row=0, column=column, sticky="ew", padx=(0 if column == 0 else 4, 0))

    def _card(self, parent):
        return tk.Frame(parent, bg=PANEL, highlightbackground=BORDER, highlightthickness=1)

    def _label(self, parent, text):
        return tk.Label(parent, text=text, bg=PANEL, fg=MUTED, font=("Sans", 8, "bold"))

    def _section_title(self, parent, title, subtitle):
        wrap = tk.Frame(parent, bg=PANEL)
        wrap.pack(fill="x", padx=16, pady=(14, 9))
        tk.Label(wrap, text=title, bg=PANEL, fg=FG, font=("Sans", 11, "bold")).pack(anchor="w")
        tk.Label(wrap, text=subtitle, bg=PANEL, fg=MUTED, font=("Sans", 8)).pack(anchor="w", pady=(3, 0))

    def _build_display_tab(self):
        card = self._card(self.display_tab)
        card.pack(fill="x", pady=(12, 10))
        self._section_title(card, "Geometria do monitor", "Resolução, orientação e reflexão da imagem.")
        grid = tk.Frame(card, bg=PANEL)
        grid.pack(fill="x", padx=16, pady=(2, 16))
        self.mode_box = self._field(grid, "RESOLUÇÃO", self.mode_var, self.mode_box_values(), 0, 0, self.on_display_change)
        self._field(grid, "ORIENTAÇÃO", self.rotation_var,
                    list(ROTATION_LABELS), 0, 1, self.on_display_change)
        self._field(grid, "REFLEXÃO", self.reflect_var,
                    list(REFLECTION_LABELS), 1, 0, self.on_display_change)
        self.orientation_help = tk.Label(grid,
            text="Normal • Esquerda • Direita • Invertida\nReflexão X/Y espelha a imagem.",
            bg=PANEL, fg=MUTED, justify="left", font=("Sans", 8))
        self.orientation_help.grid(row=1, column=1, sticky="w", padx=10, pady=10)
        action = tk.Frame(card, bg=PANEL)
        action.pack(fill="x", padx=16, pady=(0, 14))
        ttk.Button(action, text="Aplicar geometria", style="Accent.TButton",
                   command=self.apply_geometry).pack(side="left")
        ttk.Button(action, text="Recarregar modos", command=self.refresh_monitors).pack(side="left", padx=8)

        note = tk.Label(self.display_tab,
            text="A alteração de resolução pode reorganizar janelas. Se a imagem ficar fora do esperado, use a opção de orientação normal e reaplique a resolução anterior.",
            bg=BG, fg=MUTED, justify="left", wraplength=820, font=("Sans", 8))
        note.pack(fill="x", padx=4, pady=4)

    def _field(self, parent, label, variable, values, row, col, callback):
        cell = tk.Frame(parent, bg=PANEL)
        cell.grid(row=row, column=col, sticky="ew", padx=(0, 18), pady=8)
        tk.Label(cell, text=label, bg=PANEL, fg=MUTED, font=("Sans", 8, "bold")).pack(anchor="w", pady=(0, 5))
        combo = ttk.Combobox(cell, textvariable=variable, values=values, state="readonly", width=23)
        combo.pack(fill="x")
        combo.bind("<<ComboboxSelected>>", callback)
        parent.grid_columnconfigure(col, weight=1)
        return combo

    def _build_color_tab(self):
        card = self._card(self.color_tab)
        card.pack(fill="x", pady=(12, 10))
        self._section_title(card, "Ajustes rápidos de cor", "Atalhos de cor. Perfis completos de monitor e cor ficam no gerenciador unificado acima.")
        row = tk.Frame(card, bg=PANEL)
        row.pack(fill="x", padx=16, pady=(0, 15))
        self.color_preset_var = tk.StringVar(value="Natural")
        self.last_applied_color_preset = "Natural"
        self._loading_color_values = False
        self.color_preset_box = ttk.Combobox(
            row, textvariable=self.color_preset_var,
            values=self._color_preset_options(), state="readonly"
        )
        self.color_preset_box.pack(side="left", fill="x", expand=True, padx=(0, 8))
        ttk.Button(row, text="Aplicar e salvar cores", style="Accent.TButton",
                   command=self.apply_selected_colors, width=22).pack(side="left")

        controls = self._card(self.color_tab)
        controls.pack(fill="both", expand=True, pady=(0, 10))
        self._section_title(controls, "Ajuste fino", "Os sliders apenas alteram os valores. Use «Aplicar e salvar cores» para aplicar e guardar a configuração.")
        self._add_slider(controls, "brightness", "Brilho digital", "Reduz a intensidade geral da imagem", 0.05, 1.0)
        self._add_slider(controls, "red", "Vermelho", "Ganho do canal vermelho", 0.05, 1.5)
        self._add_slider(controls, "green", "Verde", "Ganho do canal verde", 0.05, 1.5)
        self._add_slider(controls, "blue", "Azul", "Reduza para deixar a imagem mais quente", 0.05, 1.5)

    def _color_preset_options(self):
        entries = {name: ("builtin", values) for name, values in BUILTIN_PRESETS.items()}
        custom_labels = []
        for label, path in getattr(self, "_preset_paths", {}).items():
            display = f"Personalizado · {label}"
            suffix = 2
            while display in entries:
                display = f"Personalizado · {label} ({suffix})"
                suffix += 1
            entries[display] = ("file", path)
            custom_labels.append(display)
        self._color_preset_entries = entries
        return ["Ajuste manual", *BUILTIN_PRESETS.keys(), *custom_labels]

    def _refresh_color_preset_options(self):
        if not hasattr(self, "color_preset_box"):
            return
        current = self.color_preset_var.get()
        values = self._color_preset_options()
        self.color_preset_box.configure(values=values)
        if current not in values:
            self.color_preset_var.set("Ajuste manual" if current == "Ajuste manual" else "Natural")

    def _add_slider(self, parent, key, title, desc, low, high):
        row = tk.Frame(parent, bg=PANEL)
        row.pack(fill="x", padx=16, pady=5)
        top = tk.Frame(row, bg=PANEL)
        top.pack(fill="x")
        tk.Label(top, text=title, bg=PANEL, fg=FG, font=("Sans", 9, "bold")).pack(side="left")
        value = tk.Label(top, text=f"{self.vars[key].get():.2f}", bg=PANEL, fg=ACCENT,
                         font=("Monospace", 9))
        value.pack(side="right")
        tk.Label(row, text=desc, bg=PANEL, fg=MUTED, font=("Sans", 8)).pack(anchor="w")
        def changed(raw):
            value.configure(text=f"{float(raw):.2f}")
            if not self._loading_color_values:
                self.color_preset_var.set("Ajuste manual")
                self.status_var.set(
                    "Ajustes de cor modificados. Clique em «Aplicar e salvar cores» para aplicar."
                )
        scale = ttk.Scale(row, from_=low, to=high, variable=self.vars[key],
                          orient="horizontal", command=changed)
        scale.pack(fill="x", pady=(2, 4))

    def mode_box_values(self):
        return self.monitors[self.output]["modes"]

    def _refresh_mode_values(self):
        # Find the resolution combobox created by _field.
        if hasattr(self, "mode_box"):
            self.mode_box.configure(values=self.mode_box_values())

    def _monitor_hint(self):
        info = self.monitors[self.output]
        return f"{self.output}  •  {len(info['modes'])} resoluções disponíveis"

    def refresh_monitors(self):
        try:
            self.monitors = parse_monitors()
            if not self.monitors:
                raise RuntimeError("Nenhum monitor conectado.")
            if self.output not in self.monitors:
                self.output = next(iter(self.monitors))
                self.output_var.set(self.output)
            self.output_box.configure(values=list(self.monitors))
            for name, monitor_info in self.monitors.items():
                self.applied_geometry.setdefault(name, {
                    "mode": monitor_info.get("mode"), "rotation": monitor_info.get("rotation", "normal"),
                    "reflection": "normal"
                })
            info = self.monitors[self.output]
            self.mode_var.set(info["mode"] or (info["modes"][0] if info["modes"] else ""))
            self._refresh_mode_values()
            self.monitor_hint.configure(text=self._monitor_hint())
            self.status_var.set("Lista de monitores e resoluções atualizada.")
        except Exception as exc:
            self.status_var.set(f"Falha ao atualizar: {exc}")

    def on_output_change(self, _event=None):
        self.output = self.output_var.get()
        info = self.monitors[self.output]
        self.mode_var.set(info["mode"] or (info["modes"][0] if info["modes"] else ""))
        self.rotation_var.set(ROTATION_NAMES.get(info["rotation"], "Normal"))
        self.reflect_var.set("Sem espelhamento")
        self._refresh_mode_values()
        self.monitor_hint.configure(text=self._monitor_hint())
        self.status_var.set(f"Monitor selecionado: {self.output}. A geometria não foi alterada.")

    def on_display_change(self, _event=None):
        self.status_var.set("Opções alteradas. Clique em «Aplicar geometria» para confirmar.")

    def _timed_confirmation(self, title: str, detail: str, seconds: int = 10) -> bool:
        """Ask whether to keep a display change; timeout and window close mean revert."""
        dialog = tk.Toplevel(self.root)
        dialog.title(title)
        dialog.transient(self.root)
        dialog.resizable(False, False)
        dialog.configure(bg=BG)
        result = {"keep": False, "remaining": seconds, "after": None}

        body = tk.Frame(dialog, bg=PANEL, highlightbackground=BORDER, highlightthickness=1)
        body.pack(fill="both", expand=True, padx=10, pady=10)
        tk.Label(body, text="Manter esta configuração?", bg=PANEL, fg=FG,
                 font=("Sans", 12, "bold")).pack(anchor="center", pady=(17, 7))
        tk.Label(body, text=detail, bg=PANEL, fg=MUTED, justify="center",
                 wraplength=430, font=("Sans", 9)).pack(fill="x", padx=20)
        countdown = tk.Label(body, text="", bg=PANEL, fg=ACCENT, font=("Sans", 9, "bold"))
        countdown.pack(pady=(10, 7))
        buttons = tk.Frame(body, bg=PANEL)
        buttons.pack(pady=(0, 12))

        def finish(keep: bool):
            if not dialog.winfo_exists():
                return
            result["keep"] = keep
            if result["after"] is not None:
                try:
                    dialog.after_cancel(result["after"])
                except tk.TclError:
                    pass
            try:
                dialog.grab_release()
            except tk.TclError:
                pass
            dialog.destroy()

        dialog.protocol("WM_DELETE_WINDOW", lambda: finish(False))
        ttk.Button(buttons, text="Reverter", command=lambda: finish(False),
                   width=19).grid(row=0, column=0, padx=7, ipadx=2)
        ttk.Button(buttons, text="Manter configuração", style="Accent.TButton",
                   command=lambda: finish(True), width=21).grid(row=0, column=1, padx=7, ipadx=2)

        # Measure the fully populated dialog before fixing its dimensions.
        # This avoids clipping/localized labels and theme-dependent button sizes.
        dialog.update_idletasks()
        width = max(500, dialog.winfo_reqwidth())
        height = max(235, dialog.winfo_reqheight())
        dialog.minsize(width, height)
        dialog.maxsize(width, height)
        self.root.update_idletasks()
        x = self.root.winfo_rootx() + max(0, (self.root.winfo_width() - width) // 2)
        y = self.root.winfo_rooty() + max(0, (self.root.winfo_height() - height) // 2)
        dialog.geometry(f"{width}x{height}+{x}+{y}")
        dialog.bind("<Escape>", lambda _event: finish(False))
        dialog.bind("<Return>", lambda _event: finish(True))

        def tick():
            if not dialog.winfo_exists():
                return
            countdown.configure(text=f"A configuração anterior será restaurada em {result['remaining']} s.")
            if result["remaining"] <= 0:
                finish(False)
                return
            result["remaining"] -= 1
            result["after"] = dialog.after(1000, tick)

        dialog.grab_set()
        dialog.focus_force()
        tick()
        self.root.wait_window(dialog)
        return result["keep"]

    def show_about(self):
        """Display the application's About page as a compact product banner."""
        dialog = tk.Toplevel(self.root)
        dialog.title(f"Sobre o {APP_NAME}")
        dialog.transient(self.root)
        dialog.resizable(False, False)
        dialog.configure(bg=BG)

        banner = tk.Frame(dialog, bg=PANEL, highlightbackground=BORDER, highlightthickness=1)
        banner.pack(fill="x", padx=12, pady=(12, 8))
        brand = tk.Frame(banner, bg=PANEL)
        brand.pack(fill="x", padx=20, pady=(18, 8))
        tk.Label(brand, text="◧", bg=PANEL, fg=FG,
                 font=("Sans", 34, "bold")).pack(side="left", padx=(0, 14))
        title_area = tk.Frame(brand, bg=PANEL)
        title_area.pack(side="left", fill="x", expand=True)
        tk.Label(title_area, text="DISPLAY ATELIER", bg=PANEL, fg=FG,
                 font=("Sans", 17, "bold")).pack(anchor="w")
        tk.Label(title_area, text="MONITOR CONTROL CENTER  /  X11", bg=PANEL, fg=MUTED,
                 font=("Sans", 8, "bold")).pack(anchor="w", pady=(3, 0))
        tk.Label(banner, text="Controle de monitor, imagem e cor em um só lugar.",
                 bg=PANEL, fg=FG, justify="left", wraplength=440,
                 font=("Sans", 10)).pack(fill="x", padx=22, pady=(5, 18))

        content = tk.Frame(dialog, bg=PANEL, highlightbackground=BORDER, highlightthickness=1)
        content.pack(fill="both", expand=True, padx=12, pady=(0, 8))
        sections = (
            ("Por que foi criado", "O Display Atelier nasceu para oferecer no Linux/X11 uma forma gráfica, direta e independente de controlar a configuração dos monitores — incluindo ajustes de cor que normalmente ficam espalhados por ferramentas diferentes."),
            ("Criadores", "Idealizado e desenvolvido por Darlyson Gabriel, em colaboração com ChatGPT (OpenAI)."),
            ("Principais recursos", "\n".join((
                "• Detecção de monitores e resoluções via XRandR",
                "• Resolução, orientação e espelhamento",
                "• Brilho digital e ajuste independente de gamma RGB",
                "• Perfis completos importáveis e exportáveis (.datelier)",
                "• Confirmação temporizada e restauração automática para alterações de tela",
            ))),
        )
        for heading, description in sections:
            tk.Label(content, text=heading.upper(), bg=PANEL, fg=FG,
                     font=("Sans", 9, "bold")).pack(anchor="w", padx=14, pady=(10, 3))
            tk.Label(content, text=description, bg=PANEL, fg=MUTED, justify="left",
                     anchor="w", wraplength=470, font=("Sans", 9)).pack(fill="x", padx=14)

        footer = tk.Frame(dialog, bg=BG)
        footer.pack(fill="x", padx=18, pady=(4, 14))
        tk.Label(footer, text="Feito para Linux • X11 • Python + Tkinter",
                 bg=BG, fg=MUTED, font=("Sans", 8)).pack(side="left")
        ttk.Button(footer, text="Fechar", command=dialog.destroy, width=12).pack(side="right")
        dialog.update_idletasks()
        width = max(540, dialog.winfo_reqwidth())
        height = dialog.winfo_reqheight()
        self.root.update_idletasks()
        x = self.root.winfo_rootx() + max(0, (self.root.winfo_width() - width) // 2)
        y = self.root.winfo_rooty() + max(0, (self.root.winfo_height() - height) // 2)
        dialog.geometry(f"{width}x{height}+{x}+{y}")
        dialog.grab_set()
        dialog.focus_force()
        dialog.bind("<Escape>", lambda _event: dialog.destroy())
        self.root.wait_window(dialog)

    def _restore_snapshot(self, snapshot: dict) -> None:
        output = snapshot["output"]
        if output not in self.monitors:
            raise RuntimeError(f"O monitor anterior {output} não está mais conectado.")
        if snapshot.get("mode"):
            apply_display(output, snapshot["mode"], snapshot.get("rotation", "normal"),
                          snapshot.get("reflection", "normal"))
        apply_color(output, snapshot["brightness"], snapshot["red"], snapshot["green"], snapshot["blue"])

    def _restore_controls_from_snapshot(self, snapshot: dict) -> None:
        self.output = snapshot["output"]
        self.output_var.set(self.output)
        self._refresh_mode_values()
        if snapshot.get("mode"):
            self.mode_var.set(snapshot["mode"])
        self.rotation_var.set(ROTATION_NAMES.get(snapshot.get("rotation", "normal"), "Normal"))
        self.reflect_var.set(REFLECTION_NAMES.get(snapshot.get("reflection", "normal"), "Sem espelhamento"))
        self.applied_geometry[self.output] = {
            "mode": snapshot.get("mode"), "rotation": snapshot.get("rotation", "normal"),
            "reflection": snapshot.get("reflection", "normal"),
        }
        for key in ("brightness", "red", "green", "blue"):
            self.vars[key].set(snapshot[key])
        self.monitor_hint.configure(text=self._monitor_hint())

    def apply_geometry(self):
        try:
            previous = capture_live_state(self.output)
            previous.update(self.applied_geometry.get(self.output, {}))
            rotation = ROTATION_LABELS[self.rotation_var.get()]
            reflection = REFLECTION_LABELS[self.reflect_var.get()]
            apply_display(self.output, self.mode_var.get(), rotation, reflection)
            keep = self._timed_confirmation(
                "Confirmar resolução",
                f"Nova configuração: {self.output} • {self.mode_var.get()} • {self.rotation_var.get()}.\n\nSe a imagem estiver correta, mantenha a configuração.",
            )
            if not keep:
                self._restore_snapshot(previous)
                self._restore_controls_from_snapshot(previous)
                self.status_var.set("Tempo esgotado ou alteração rejeitada. Configuração anterior restaurada.")
                return
            self.applied_geometry[self.output] = {
                "mode": self.mode_var.get(), "rotation": rotation, "reflection": reflection
            }
            self.status_var.set(f"Configuração mantida em {self.output}: {self.mode_var.get()}.")
        except Exception as exc:
            try:
                if 'previous' in locals():
                    self._restore_snapshot(previous)
                    self._restore_controls_from_snapshot(previous)
            except Exception as rollback_error:
                messagebox.showerror(APP_NAME, f"Falha ao aplicar e ao restaurar a configuração:\n{exc}\n\nFalha na restauração: {rollback_error}", parent=self.root)
                return
            messagebox.showerror(APP_NAME, str(exc), parent=self.root)
            self.status_var.set(f"Erro ao aplicar geometria: {exc}")

    def apply_colors(self):
        previous = None
        previous_preset = getattr(self, "last_applied_color_preset", "Natural")
        try:
            previous = capture_live_state(self.output)
            previous.update(self.applied_geometry.get(self.output, {}))
            values = {key: self.vars[key].get() for key in ("brightness", "red", "green", "blue")}
            apply_color(self.output, *(values[key] for key in ("brightness", "red", "green", "blue")))
            keep = self._timed_confirmation(
                "Confirmar esquema de cores",
                "O brilho e os canais RGB foram alterados. Se as cores estiverem corretas, mantenha esta configuração.",
            )
            if not keep:
                self._restore_snapshot(previous)
                for key in ("brightness", "red", "green", "blue"):
                    self.vars[key].set(previous[key])
                self.color_preset_var.set(previous_preset)
                self.status_var.set("Alteração de cores revertida; valores anteriores restaurados.")
                return
            self.last_applied_color_preset = self.color_preset_var.get()
            if self.save_current():
                self.status_var.set(f"Esquema de cores aplicado e salvo para a próxima abertura em {self.output}.")
        except Exception as exc:
            if previous is not None:
                try:
                    self._restore_snapshot(previous)
                    for key in ("brightness", "red", "green", "blue"):
                        self.vars[key].set(previous[key])
                    self.color_preset_var.set(previous_preset)
                except Exception as rollback_error:
                    messagebox.showerror(APP_NAME, f"Falha ao aplicar cores e restaurar o estado anterior:\n{exc}\n\nFalha na restauração: {rollback_error}", parent=self.root)
                    return
            messagebox.showerror(APP_NAME, str(exc), parent=self.root)
            self.status_var.set(f"Erro ao aplicar cor: {exc}")

    def apply_profile(self, profile: dict, show_messages: bool = True):
        if profile.get("format") != "display-atelier-preset":
            raise ValueError("Este arquivo não parece ser um preset do Display Atelier.")
        monitor = profile.get("monitor", {})
        color = profile.get("color", {})
        if not isinstance(monitor, dict) or not isinstance(color, dict):
            raise ValueError("A estrutura do preset está inválida.")
        previous = capture_live_state(self.output)
        previous.update(self.applied_geometry.get(self.output, {}))
        previous_output = self.output
        target_output = monitor.get("output", self.output)
        if target_output not in self.monitors:
            if show_messages:
                messagebox.showwarning(APP_NAME,
                    f"O preset foi criado para «{target_output}», mas esse monitor não está conectado. Será aplicado em {self.output}.",
                    parent=self.root)
            target_output = self.output
        target_previous = previous if target_output == previous_output else capture_live_state(target_output)
        if target_output != previous_output:
            target_previous.update(self.applied_geometry.get(target_output, {}))
        available = self.monitors[target_output]["modes"]
        mode = monitor.get("mode")
        if mode not in available:
            mode = self.monitors[target_output]["mode"] or (available[0] if available else None)
        rotation = monitor.get("rotation", "normal")
        reflection = monitor.get("reflection", "normal")
        if rotation not in ROTATION_NAMES:
            rotation = "normal"
        if reflection not in REFLECTION_NAMES:
            reflection = "normal"
        normalized = {}
        for key in ("brightness", "red", "green", "blue"):
            try:
                value = float(color.get(key, 1.0))
                if not math.isfinite(value):
                    raise ValueError
                normalized[key] = max(0.05, min(1.0 if key == "brightness" else 1.5, value))
            except (ValueError, TypeError):
                normalized[key] = 1.0
        try:
            if mode:
                apply_display(target_output, mode, rotation, reflection)
            apply_color(target_output, *(normalized[key] for key in ("brightness", "red", "green", "blue")))
            keep = self._timed_confirmation(
                "Confirmar perfil completo",
                f"Perfil: {profile.get('name', 'Sem nome')}\nMonitor: {target_output} • {mode or 'modo atual'}\n\nMantenha a configuração se a imagem estiver correta.",
            )
            if not keep:
                if target_output != previous_output:
                    self._restore_snapshot(target_previous)
                self._restore_snapshot(previous)
                self._restore_controls_from_snapshot(previous)
                self.status_var.set("Perfil rejeitado ou tempo esgotado. Estado anterior restaurado.")
                return
            self.applied_geometry[target_output] = {"mode": mode, "rotation": rotation, "reflection": reflection}
            self.output = target_output
            self.output_var.set(target_output)
            self._refresh_mode_values()
            self.mode_var.set(mode or self.mode_var.get())
            self.rotation_var.set(ROTATION_NAMES[rotation])
            self.reflect_var.set(REFLECTION_NAMES[reflection])
            for key, value in normalized.items():
                self.vars[key].set(value)
            color_preset = profile.get("color_preset")
            custom_label = f"Personalizado · {profile.get('name', '')}"
            if color_preset in getattr(self, "_color_preset_entries", {}):
                selected_color_preset = color_preset
            elif custom_label in getattr(self, "_color_preset_entries", {}):
                selected_color_preset = custom_label
            else:
                selected_color_preset = "Ajuste manual"
            self.color_preset_var.set(selected_color_preset)
            self.last_applied_color_preset = selected_color_preset
            self.monitor_hint.configure(text=self._monitor_hint())
            self.status_var.set(f"Perfil «{profile.get('name', 'Personalizado')}» aplicado e confirmado.")
        except Exception as exc:
            try:
                if target_output != previous_output:
                    self._restore_snapshot(target_previous)
                self._restore_snapshot(previous)
                self._restore_controls_from_snapshot(previous)
                self.output = previous_output
            except Exception as rollback_error:
                raise RuntimeError(f"{exc}\nTambém falhou a restauração do estado anterior: {rollback_error}") from exc
            raise

    def apply_selected_colors(self):
        selected = self.color_preset_var.get()
        if selected == "Ajuste manual":
            self.apply_colors()
            return

        entry = self._color_preset_entries.get(selected)
        if entry is None:
            messagebox.showwarning(APP_NAME, "Selecione um preset de cor válido.", parent=self.root)
            return

        try:
            kind, source = entry
            if kind == "builtin":
                color = source
            else:
                profile = load_json(source)
                if profile.get("format") != "display-atelier-preset":
                    raise ValueError("O arquivo selecionado não é um perfil válido do Display Atelier.")
                color = profile.get("color", {})
                if not isinstance(color, dict):
                    raise ValueError("A seção de cores do perfil está inválida.")

            limits = {"brightness": (0.05, 1.0), "red": (0.05, 1.5),
                      "green": (0.05, 1.5), "blue": (0.05, 1.5)}
            normalized = {}
            for key, (minimum, maximum) in limits.items():
                value = float(color.get(key, 1.0))
                if not math.isfinite(value) or not minimum <= value <= maximum:
                    raise ValueError(f"O valor de {key} está fora do intervalo permitido.")
                normalized[key] = value

            self._loading_color_values = True
            try:
                for key, value in normalized.items():
                    self.vars[key].set(value)
            finally:
                self._loading_color_values = False
            self.apply_colors()
        except (OSError, ValueError, TypeError, AttributeError) as exc:
            self.color_preset_var.set(self.last_applied_color_preset)
            messagebox.showerror(APP_NAME, f"Não foi possível aplicar o preset de cor:\n{exc}", parent=self.root)
            self.status_var.set(f"Erro ao carregar preset de cor: {exc}")

    def apply_color_preset(self):
        self.apply_selected_colors()

    def reset_colors(self):
        self.color_preset_var.set("Natural")
        self.apply_selected_colors()

    def current_profile(self) -> dict:
        return {
            "format": "display-atelier-preset",
            "version": 2,
            "name": "Perfil personalizado",
            "monitor": {
                "output": self.output,
                "mode": self.mode_var.get(),
                "rotation": ROTATION_LABELS[self.rotation_var.get()],
                "reflection": REFLECTION_LABELS[self.reflect_var.get()],
            },
            "color_preset": self.color_preset_var.get() if hasattr(self, "color_preset_var") else "Natural",
            "color": {key: round(var.get(), 3) for key, var in self.vars.items()},
        }

    def _native_file_dialog(self, save: bool, filename: str = "") -> str:
        """Use the desktop's GTK/KDE file chooser instead of Tk's built-in dialog."""
        PRESET_DIR.mkdir(parents=True, exist_ok=True)
        initial = str(PRESET_DIR / filename) if filename else str(PRESET_DIR)
        if shutil.which("zenity"):
            command = ["zenity", "--file-selection", "--title=Display Atelier"]
            if save:
                command += ["--save", "--confirm-overwrite", f"--filename={initial}"]
            else:
                command += [f"--filename={initial}"]
            command += ["--file-filter=Display Atelier presets | *.datelier *.display-preset.json *.json",
                        "--file-filter=Todos os arquivos | *"]
        elif shutil.which("kdialog"):
            filter_text = "Display Atelier presets (*.datelier *.display-preset.json *.json)"
            if save:
                command = ["kdialog", "--getsavefilename", initial, filter_text, "--title", "Salvar preset"]
            else:
                command = ["kdialog", "--getopenfilename", str(PRESET_DIR), filter_text, "--title", "Importar preset"]
        else:
            # Fallback only when no desktop-native chooser is installed.
            if save:
                return filedialog.asksaveasfilename(
                    parent=self.root, title="Salvar preset", initialdir=str(PRESET_DIR),
                    initialfile=filename, defaultextension=".datelier",
                    filetypes=[("Presets Display Atelier", "*.datelier *.display-preset.json *.json"), ("Todos os arquivos", "*.*")])
            return filedialog.askopenfilename(
                parent=self.root, title="Importar preset", initialdir=str(PRESET_DIR),
                filetypes=[("Presets Display Atelier", "*.datelier *.display-preset.json *.json"), ("Todos os arquivos", "*.*")])
        result = subprocess.run(command, text=True, capture_output=True)
        if result.returncode != 0:
            return ""
        return result.stdout.strip()

    def export_preset(self):
        name = simpledialog.askstring(APP_NAME, "Nome do preset:", parent=self.root)
        if not name or not name.strip():
            return
        profile = self.current_profile()
        profile["name"] = name.strip()
        safe = re.sub(r"[^A-Za-z0-9._-]+", "-", name.strip()).strip("-") or "preset"
        path_text = self._native_file_dialog(save=True, filename=f"{safe}.datelier")
        if not path_text:
            return
        path = Path(path_text)
        if path.suffix.lower() not in (".datelier", ".json"):
            path = path.with_suffix(".datelier")
        try:
            save_json(path, profile)
            self.refresh_preset_list(select_path=path)
            self.status_var.set(f"Preset salvo: {path}")
        except OSError as exc:
            messagebox.showerror(APP_NAME, str(exc), parent=self.root)

    def load_preset(self):
        path_text = self._native_file_dialog(save=False)
        if not path_text:
            return
        path = Path(path_text)
        try:
            profile = load_json(path)
            self.apply_profile(profile)
            self.status_var.set(f"Preset carregado: {profile.get('name', path.name)}")
            self.refresh_preset_list(select_path=path)
        except (OSError, ValueError, TypeError) as exc:
            messagebox.showerror(APP_NAME, f"Não foi possível carregar o preset:\n{exc}", parent=self.root)

    def _preset_files(self):
        PRESET_DIR.mkdir(parents=True, exist_ok=True)
        files = list(PRESET_DIR.glob("*.datelier"))
        # Compatibilidade com arquivos exportados pela versão anterior.
        files += list(PRESET_DIR.glob("*.display-preset.json"))
        files += [p for p in PRESET_DIR.glob("*.json") if not p.name.endswith(".display-preset.json")]
        return sorted(set(files))

    def list_saved_presets(self):
        labels = []
        self._preset_paths = {}
        for path in self._preset_files():
            try:
                data = load_json(path)
                label = str(data.get("name") or path.stem)
            except (OSError, ValueError, TypeError, AttributeError):
                label = path.stem
            display = label
            suffix = 2
            while display in self._preset_paths:
                display = f"{label} ({suffix})"
                suffix += 1
            self._preset_paths[display] = path
            labels.append(display)
        return labels

    def refresh_preset_list(self, select_path: Path | None = None):
        if hasattr(self, "preset_box"):
            values = self.list_saved_presets()
            self.preset_box.configure(values=values)
            self._refresh_color_preset_options()
            if select_path is not None:
                for label, path in self._preset_paths.items():
                    if path.resolve() == select_path.resolve():
                        self.preset_var.set(label)
                        break

    def load_selected_preset(self):
        selected = self.preset_var.get()
        path = getattr(self, "_preset_paths", {}).get(selected)
        if not path or not path.exists():
            messagebox.showinfo(APP_NAME, "Selecione um perfil salvo ou use «Importar arquivo».", parent=self.root)
            return
        try:
            profile = load_json(path)
            self.apply_profile(profile)
            self.status_var.set(f"Perfil carregado: {profile.get('name', selected)}")
        except (OSError, ValueError, TypeError, AttributeError) as exc:
            messagebox.showerror(APP_NAME, f"Não foi possível carregar o perfil:\n{exc}", parent=self.root)

    def delete_preset(self):
        selected = self.preset_var.get()
        path = getattr(self, "_preset_paths", {}).get(selected)
        if not path or not path.exists():
            messagebox.showinfo(APP_NAME, "Esse perfil não foi encontrado na pasta de presets.", parent=self.root)
            return
        if messagebox.askyesno(APP_NAME, f"Excluir o perfil «{selected}»?", parent=self.root):
            path.unlink(missing_ok=True)
            self.refresh_preset_list()
            self.preset_var.set("")
            self.status_var.set(f"Perfil excluído: {selected}")

    def save_current(self) -> bool:
        try:
            # Persist only the last actually applied state, never an unconfirmed
            # value that happens to remain selected in a combobox or slider.
            live = capture_live_state(self.output)
            live.update(self.applied_geometry.get(self.output, {}))
            profile = self.current_profile()
            profile["name"] = "Configuração atual"
            profile["monitor"] = {
                "output": self.output, "mode": live.get("mode") or self.mode_var.get(),
                "rotation": live.get("rotation", "normal"),
                "reflection": live.get("reflection", "normal"),
            }
            profile["color"] = {key: round(live[key], 3) for key in ("brightness", "red", "green", "blue")}
            profile["color_preset"] = getattr(self, "last_applied_color_preset", "Natural")
            save_json(CONFIG_FILE, profile)
            self.status_var.set(f"Última configuração aplicada salva em {CONFIG_FILE}")
            return True
        except (OSError, RuntimeError, ValueError) as exc:
            messagebox.showerror(APP_NAME, str(exc), parent=self.root)
            return False

    def close(self):
        self.save_current()
        self.root.destroy()


def cli_mode():
    try:
        monitors = parse_monitors()
    except Exception as exc:
        print(f"Erro: {exc}")
        return 1
    if not monitors:
        print("Nenhum monitor conectado.")
        return 1
    print(f"{APP_NAME} — modo terminal")
    print("Monitores:")
    for name, info in monitors.items():
        print(f"  {name}: atual={info['mode']} | modos={', '.join(info['modes'])}")
    print("Comandos: modo <monitor> <resolução>, girar <monitor> <normal|left|right|inverted>, sair")
    while True:
        try:
            parts = input("display-atelier> ").strip().split()
        except (EOFError, KeyboardInterrupt):
            print()
            break
        if not parts:
            continue
        try:
            if parts[0] in ("sair", "exit", "quit"):
                break
            if parts[0] == "modo" and len(parts) == 3:
                xrandr(["--output", parts[1], "--mode", parts[2]])
                print("Resolução aplicada.")
            elif parts[0] == "girar" and len(parts) == 3:
                xrandr(["--output", parts[1], "--rotate", parts[2]])
                print("Orientação aplicada.")
            else:
                print("Comando inválido.")
        except Exception as exc:
            print(f"Erro: {exc}")
    return 0


def terminal_fallback():
    candidates = ["xfce4-terminal", "kitty", "st", "xterm"]
    terminal = next((name for name in candidates if shutil.which(name)), None)
    if not terminal:
        print("A GUI não abriu e nenhum terminal conhecido foi encontrado.")
        return 1
    command = [sys.executable, str(Path(__file__).resolve()), "--cli"]
    if terminal == "xfce4-terminal":
        import shlex
        subprocess.Popen([terminal, "--title=Display Atelier", "--hold", "--command",
                          shlex.join(command)])
    elif terminal == "kitty":
        subprocess.Popen([terminal, "--title", APP_NAME, *command])
    elif terminal == "st":
        subprocess.Popen([terminal, "-T", APP_NAME, "-e", *command])
    else:
        subprocess.Popen([terminal, "-title", APP_NAME, "-e", *command])
    return 0


def main():
    parser = argparse.ArgumentParser(description=APP_NAME)
    parser.add_argument("--cli", action="store_true")
    args = parser.parse_args()
    if args.cli:
        return cli_mode()
    try:
        if tk is None:
            raise ImportError("Tkinter não está instalado.")
        root = tk.Tk()
        DisplayAtelier(root)
        root.mainloop()
        return 0
    except Exception as exc:
        if shutil.which("zenity"):
            subprocess.run(["zenity", "--warning", "--title=Display Atelier",
                            "--text=A interface gráfica não pôde ser aberta. O aplicativo tentará iniciar no terminal.\n\n" + str(exc)])
        elif shutil.which("kdialog"):
            subprocess.run(["kdialog", "--sorry",
                            "A interface gráfica não pôde ser aberta. O aplicativo tentará iniciar no terminal.\n\n" + str(exc)])
        return terminal_fallback()


if __name__ == "__main__":
    raise SystemExit(main())
