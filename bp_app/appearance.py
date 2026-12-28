"""Application appearance and its local preference."""

import json
import os
import tempfile
import tkinter as tk
import weakref
from tkinter import ttk


DARK_BACKGROUND = "#202124"
DARK_SURFACE = "#303238"
DARK_TEXT = "#f1f3f4"
DARK_DISABLED = "#aeb4bc"
DARK_SELECT = "#365f8a"
DARK_THEME = "MeaTabularDark"
LIGHT_THEME = "MeaTabularLight"


def load_dark_mode(path):
    try:
        with path.open(encoding="utf-8") as file:
            data = json.load(file)
    except FileNotFoundError:
        return False
    if not isinstance(data, dict) or type(data.get("dark_mode")) is not bool:
        raise ValueError("The appearance preference is invalid.")
    return data["dark_mode"]


def save_dark_mode(path, enabled):
    _save_preference(path, {"dark_mode": enabled}, ".appearance-")


def load_chart_accessibility(path, choices):
    try:
        with path.open(encoding="utf-8") as file:
            data = json.load(file)
    except FileNotFoundError:
        return "Normal Vision"
    if not isinstance(data, dict) or not isinstance(data.get("palette"), str) or data["palette"] not in choices:
        raise ValueError("The chart accessibility preference is invalid.")
    return data["palette"]


def save_chart_accessibility(path, palette):
    _save_preference(path, {"palette": palette}, ".chart-accessibility-")


def _save_preference(path, data, prefix):
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w", encoding="utf-8", dir=path.parent, prefix=prefix, suffix=".tmp", delete=False,
        ) as file:
            temporary = file.name
            json.dump(data, file)
            file.write("\n")
        os.replace(temporary, path)
        temporary = None
    finally:
        if temporary is not None:
            os.unlink(temporary)


def apply_current_appearance(widget):
    appearance = getattr(widget._root(), "_appearance_controller", None)
    if appearance is not None and appearance.dark:
        appearance.apply_widget_tree(widget)


def apply_popup_appearance(window):
    appearance = getattr(window._root(), "_appearance_controller", None)
    if appearance is not None:
        window._themed_popup = True
        appearance.apply_popup_tree(window)
        appearance.apply_widget_tree(window)


def center_window(window, parent):
    root = parent._root()
    apply_popup_appearance(window)
    root.update_idletasks()
    window.update_idletasks()
    x = root.winfo_rootx() + (root.winfo_width() - window.winfo_reqwidth()) // 2
    y = root.winfo_rooty() + (root.winfo_height() - window.winfo_reqheight()) // 2
    window.geometry(f"{x:+d}{y:+d}")
    window.deiconify()
    window.update_idletasks()
    x += round(root.winfo_rootx() + root.winfo_width() / 2 - window.winfo_rootx() - window.winfo_width() / 2)
    y += round(root.winfo_rooty() + root.winfo_height() / 2 - window.winfo_rooty() - window.winfo_height() / 2)
    window.geometry(f"{x:+d}{y:+d}")


class Appearance:
    def __init__(self, root, heading_font):
        self.root = root
        self.heading_font = heading_font
        self.style = ttk.Style(root)
        self.light_theme = LIGHT_THEME
        self.dark = False
        self.original_colors = weakref.WeakKeyDictionary()
        self.dropdown_colors = weakref.WeakKeyDictionary()
        sample = tk.Listbox(root)
        self.listbox_defaults = {
            option: sample.cget(option)
            for option in ("background", "foreground", "selectbackground", "selectforeground")
        }
        sample.destroy()
        if LIGHT_THEME not in self.style.theme_names():
            self.style.theme_create(LIGHT_THEME, parent="clam")
        if DARK_THEME not in self.style.theme_names():
            self.style.theme_create(DARK_THEME, parent="clam")
        self.style.theme_use(LIGHT_THEME)
        self.configure_light_theme()
        self.configure_dashboard_styles(False)
        root.bind_all("<Map>", self.on_map, add="+")

    def configure_light_theme(self):
        style = self.style
        style.configure(".", background="#f3f6fa", foreground="#203550", fieldbackground="#ffffff")
        style.configure("TFrame", background="#f3f6fa")
        style.configure("TLabel", background="#f3f6fa", foreground="#203550")
        style.configure("TLabelframe", background="#f3f6fa", foreground="#203550")
        style.configure("TLabelframe.Label", background="#f3f6fa", foreground="#203550", font=self.heading_font)
        style.configure("TButton", background="#ffffff", foreground="#203550", bordercolor="#b8c5d2",
                        padding=(7, 3))
        style.map("TButton", background=[("disabled", "#edf1f5"), ("active", "#e7f0f7")],
                  foreground=[("disabled", "#707880")])
        style.configure("TCheckbutton", background="#f3f6fa", foreground="#203550")
        style.map("TCheckbutton", background=[("active", "#f3f6fa")], foreground=[("disabled", "#707880")],
                  indicatorbackground=[("disabled", "#edf1f5"), ("selected", "#286d90")],
                  indicatorforeground=[("disabled", "#707880"), ("selected", "#ffffff")])
        style.configure("TEntry", fieldbackground="#ffffff", foreground="#203550")
        for name in ("TCombobox", "TSpinbox"):
            style.configure(name, fieldbackground="#ffffff", background="#f3f6fa",
                            foreground="#203550", arrowcolor="#60748b")
            style.map(name, fieldbackground=[("readonly", "#ffffff"), ("disabled", "#edf1f5")],
                      foreground=[("disabled", "#707880")])
        style.configure("Treeview", background="#ffffff", fieldbackground="#ffffff", foreground="#203550",
                        rowheight=27)
        style.map("Treeview", background=[("selected", "#dceafa")], foreground=[("selected", "#17365b")])
        style.configure("Treeview.Heading", background="#eaf2fc", foreground="#203550")

    def configure_dashboard_styles(self, dark):
        background = DARK_BACKGROUND if dark else "#f3f6fa"
        surface = DARK_SURFACE if dark else "#ffffff"
        foreground = DARK_TEXT if dark else "#203550"
        muted = DARK_DISABLED if dark else "#60748b"
        style = self.style
        style.configure("Dashboard.TFrame", background=background)
        border = "#555b64" if dark else "#dce4ec"
        style.configure("DashboardCard.TFrame", background=surface, bordercolor=border,
                        lightcolor=border, darkcolor=border)
        style.configure("DashboardCard.TLabel", background=surface, foreground=foreground)
        style.configure("DashboardMuted.TLabel", background=surface, foreground=muted)
        style.configure("SettingsCard.TLabelframe", background=surface, foreground=foreground,
                        relief="solid", borderwidth=1, bordercolor=border, lightcolor=border, darkcolor=border)
        style.configure("SettingsCard.TLabelframe.Label", background=surface, foreground=foreground,
                        font=self.heading_font)
        style.configure("DashboardCard.TCheckbutton", background=surface, foreground=foreground)
        style.map("DashboardCard.TCheckbutton", background=[("active", surface)],
                  foreground=[("disabled", DARK_DISABLED if dark else "#707880")])
        style.configure("Dashboard.TButton", padding=(7, 3))
        style.configure("DashboardPrimary.TButton", padding=(7, 3),
                        background="#365f8a" if dark else "#286d90", foreground="#ffffff")
        style.map("DashboardPrimary.TButton",
                  background=[("disabled", DARK_BACKGROUND if dark else "#edf1f5"),
                              ("active", "#4b79a5" if dark else "#205c7b")],
                  foreground=[("disabled", DARK_DISABLED if dark else "#707880")])
        style.configure("DashboardBrand.TLabel", background=background, foreground=DARK_TEXT if dark else "#17365b",
                        font=("TkDefaultFont", 12, "bold"))
        style.configure("History.Treeview", background=surface, fieldbackground=surface, foreground=foreground,
                        rowheight=27)
        style.map("History.Treeview", background=[("selected", DARK_SELECT if dark else "#dceafa")],
                  foreground=[("selected", DARK_TEXT if dark else "#17365b")])
        style.configure("History.Treeview.Heading", background=DARK_SURFACE if dark else "#eaf2fc",
                        foreground=foreground)
        style.configure("App.TNotebook", background=background, borderwidth=0)
        style.configure("App.TNotebook.Tab", padding=(9, 5), foreground=foreground,
                        background=DARK_SURFACE if dark else background)
        style.map("App.TNotebook.Tab",
                  background=[("selected", "#4b5059" if dark else "#ffffff")],
                  foreground=[("selected", DARK_TEXT if dark else "#1457a1")])
        for prefix, color in (("Popup", background), ("PopupCard", surface)):
            style.configure(f"{prefix}.TFrame", background=color)
            style.configure(f"{prefix}.TLabel", background=color, foreground=foreground)
            style.configure(f"{prefix}.TCheckbutton", background=color, foreground=foreground)
            style.map(f"{prefix}.TCheckbutton", background=[("active", color)],
                      foreground=[("disabled", DARK_DISABLED if dark else "#707880")])
        style.configure("Popup.TLabelframe", background=surface, foreground=foreground)
        style.configure("Popup.TLabelframe.Label", background=surface, foreground=foreground)
        style.configure("Popup.TButton", background=surface, foreground=foreground)
        style.map("Popup.TButton", background=[("active", DARK_SELECT if dark else "#eaf2fc")],
                  foreground=[("disabled", DARK_DISABLED if dark else "#707880")])
        style.configure("Popup.Treeview", background=surface, fieldbackground=surface, foreground=foreground)
        style.map("Popup.Treeview", background=[("selected", DARK_SELECT if dark else "#dceafa")],
                  foreground=[("selected", DARK_TEXT if dark else "#17365b")])
        style.configure("Popup.Treeview.Heading", background=DARK_SURFACE if dark else "#eaf2fc",
                        foreground=foreground)
        timer = "#393d45" if dark else "#f7f9fc"
        breathing = "#234344" if dark else "#d9eeec"
        breathing_text = DARK_TEXT if dark else "#173238"
        safety = "#4b4027" if dark else "#fff9ee"
        safety_text = "#fff1c8" if dark else "#5a4a2d"
        for name, color in (("ProtocolTimer", timer), ("ProtocolBreathing", breathing)):
            style.configure(f"{name}.TFrame", background=color)
            style.configure(f"{name}.TLabel", background=color,
                            foreground=breathing_text if name == "ProtocolBreathing" else foreground)
        style.configure("ProtocolSafety.TLabel", background=safety, foreground=safety_text)
        style.configure("ProtocolHeading.TLabel", background=background, foreground=foreground,
                        font=("TkDefaultFont", 14, "bold"))
        style.configure("ProtocolMuted.TLabel", background=background, foreground=muted)

    def apply_popup_tree(self, widget):
        self.apply_popup_widget(widget)
        for child in widget.winfo_children():
            self.apply_popup_tree(child)

    def apply_popup_widget(self, widget):
        if isinstance(widget, (tk.Toplevel, tk.Canvas)) and not getattr(widget, "_preserve_appearance", False):
            widget.configure(background="#f3f6fa")
        if not isinstance(widget, ttk.Widget):
            return
        style = str(widget.cget("style"))
        if style and not style.startswith(("Popup.", "PopupCard.")):
            return
        if isinstance(widget, ttk.LabelFrame):
            widget.configure(style="Popup.TLabelframe")
            return
        if isinstance(widget, ttk.Treeview):
            widget.configure(style="Popup.Treeview")
            return
        if isinstance(widget, ttk.Button):
            widget.configure(style="Popup.TButton")
            return
        parent = widget.master
        while parent is not None and not isinstance(parent, (tk.Tk, tk.Toplevel, ttk.LabelFrame)):
            parent = parent.master
        prefix = "PopupCard" if isinstance(parent, ttk.LabelFrame) else "Popup"
        for kind, suffix in ((ttk.Frame, "TFrame"), (ttk.Label, "TLabel"), (ttk.Checkbutton, "TCheckbutton")):
            if isinstance(widget, kind):
                widget.configure(style=f"{prefix}.{suffix}")
                break

    def configure_dark_theme(self):
        style = self.style
        style.configure(".", background=DARK_BACKGROUND, foreground=DARK_TEXT, fieldbackground=DARK_SURFACE)
        style.configure("TFrame", background=DARK_BACKGROUND)
        style.configure("TLabel", background=DARK_BACKGROUND, foreground=DARK_TEXT)
        style.configure("TLabelframe", background=DARK_BACKGROUND, foreground=DARK_TEXT)
        style.configure("TLabelframe.Label", background=DARK_BACKGROUND, foreground=DARK_TEXT, font=self.heading_font)
        style.configure("TButton", background=DARK_SURFACE, foreground=DARK_TEXT, bordercolor="#777d85")
        style.map("TButton", background=[("disabled", DARK_BACKGROUND), ("active", "#474c55")],
                  foreground=[("disabled", DARK_DISABLED)])
        style.configure("TCheckbutton", background=DARK_BACKGROUND, foreground=DARK_TEXT)
        style.map("TCheckbutton", background=[("active", DARK_BACKGROUND)],
                  foreground=[("disabled", DARK_DISABLED)],
                  indicatorbackground=[("disabled", DARK_BACKGROUND), ("selected", DARK_SELECT)],
                  indicatorforeground=[("disabled", DARK_DISABLED), ("selected", "#ffffff")])
        style.configure("TEntry", fieldbackground=DARK_SURFACE, foreground=DARK_TEXT, insertcolor=DARK_TEXT)
        style.map("TEntry", fieldbackground=[("disabled", "#282b30")],
                  foreground=[("disabled", DARK_DISABLED)])
        for name in ("TCombobox", "TSpinbox"):
            style.configure(name, fieldbackground=DARK_SURFACE, background=DARK_SURFACE,
                            foreground=DARK_TEXT, arrowcolor=DARK_TEXT)
            style.map(name, fieldbackground=[("readonly", DARK_SURFACE), ("disabled", "#282b30")],
                      foreground=[("disabled", DARK_DISABLED)], background=[("active", "#474c55")],
                      arrowcolor=[("disabled", DARK_DISABLED)])
        style.configure("TNotebook", background=DARK_BACKGROUND, borderwidth=0)
        style.configure("TNotebook.Tab", background=DARK_SURFACE, foreground=DARK_TEXT, padding=(9, 5))
        style.map("TNotebook.Tab", background=[("selected", "#4b5059"), ("active", "#3b3f46")])
        style.configure("Treeview", background=DARK_SURFACE, fieldbackground=DARK_SURFACE, foreground=DARK_TEXT)
        style.map("Treeview", background=[("selected", DARK_SELECT)], foreground=[("selected", "#ffffff")])
        style.configure("Treeview.Heading", background="#41454d", foreground=DARK_TEXT)
        style.map("Treeview.Heading", background=[("active", "#555b64")])
        for name in ("Horizontal.TScrollbar", "Vertical.TScrollbar"):
            style.configure(name, background="#555b64", troughcolor=DARK_BACKGROUND, arrowcolor=DARK_TEXT)
            style.map(name, background=[("active", "#707781")])
        style.configure("Horizontal.TProgressbar", background="#6fa8dc", troughcolor=DARK_SURFACE)
        style.configure("TSeparator", background="#777d85")

    def apply(self, dark):
        self.style.theme_use(DARK_THEME if dark else self.light_theme)
        if dark:
            self.configure_dark_theme()
        else:
            self.configure_light_theme()
        self.configure_dashboard_styles(dark)
        self.dark = dark
        for option, value in self.listbox_colors().items():
            resource = {"selectbackground": "selectBackground", "selectforeground": "selectForeground"}.get(
                option, option,
            )
            self.root.option_add(f"*TCombobox*Listbox.{resource}", value)
        self.apply_widget_tree(self.root)

    def listbox_colors(self):
        if self.dark:
            return {
                "background": DARK_SURFACE, "foreground": DARK_TEXT,
                "selectbackground": DARK_SELECT, "selectforeground": "#ffffff",
            }
        return self.listbox_defaults

    def apply_widget_tree(self, widget):
        self.apply_widget(widget)
        for child in widget.winfo_children():
            self.apply_widget_tree(child)

    def apply_widget(self, widget):
        if getattr(widget, "_preserve_appearance", False):
            return
        if isinstance(widget, ttk.Combobox):
            listbox = f"{widget}.popdown.f.l"
            if self.root.tk.call("winfo", "exists", listbox):
                if self.dark and widget not in self.dropdown_colors:
                    self.dropdown_colors[widget] = {
                        option: self.root.tk.call(listbox, "cget", f"-{option}")
                        for option in self.listbox_defaults
                    }
                colors = self.listbox_colors() if self.dark else self.dropdown_colors.pop(widget, self.listbox_defaults)
                for option, value in colors.items():
                    self.root.tk.call(listbox, "configure", f"-{option}", value)
            return
        if isinstance(widget, tk.Text):
            colors = {
                "background": DARK_SURFACE, "foreground": DARK_TEXT, "insertbackground": DARK_TEXT,
                "selectbackground": DARK_SELECT, "selectforeground": "#ffffff",
            }
        elif isinstance(widget, (tk.Canvas, tk.Tk, tk.Toplevel)):
            colors = {"background": DARK_BACKGROUND}
        else:
            return
        if self.dark:
            if widget not in self.original_colors:
                self.original_colors[widget] = {option: widget.cget(option) for option in colors}
            widget.configure(**colors)
        elif widget in self.original_colors:
            widget.configure(**self.original_colors.pop(widget))

    def on_map(self, event):
        if isinstance(event.widget, tk.Misc) and getattr(event.widget.winfo_toplevel(), "_themed_popup", False):
            self.apply_popup_widget(event.widget)
        if self.dark:
            self.apply_widget(event.widget)
