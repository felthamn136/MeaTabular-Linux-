"""Application message dialogs with the current popup appearance."""

import tkinter as tk
from tkinter import ttk

from .appearance import apply_popup_appearance


def _show(title, message, *, parent, buttons, default, dismissed, severity):
    root = parent._root()
    previous_grab = parent.grab_current()
    previous_focus = parent.focus_get()
    window = tk.Toplevel(parent)
    window.withdraw()
    if parent.winfo_viewable():
        window.transient(parent.winfo_toplevel())
    window.title(title)
    window.resizable(False, False)

    if getattr(root, "_appearance_controller", None) is None:
        style = ttk.Style(root)
        style.configure("Popup.TFrame", background="#f3f6fa")
        style.configure("Popup.TLabel", background="#f3f6fa", foreground="#203550")
        style.configure("Popup.TButton", background="#ffffff", foreground="#203550")
        window.configure(background="#f3f6fa")

    content = ttk.Frame(window, padding=18, style="Popup.TFrame")
    content.pack(fill="both", expand=True)
    ttk.Label(content, text=severity, style="Popup.TLabel",
              font=("TkDefaultFont", 11, "bold")).pack(anchor="w", pady=(0, 8))
    ttk.Label(content, text=message, style="Popup.TLabel", wraplength=500, justify="left").pack(anchor="w")
    actions = ttk.Frame(content, style="Popup.TFrame")
    actions.pack(fill="x", pady=(16, 0))
    result = dismissed

    def finish(value):
        nonlocal result
        result = value
        window.destroy()

    default_button = None
    for label, value in buttons:
        button = ttk.Button(actions, text=label, style="Popup.TButton", command=lambda v=value: finish(v))
        button.pack(side="left", padx=(0, 8))
        if label.lower() == default:
            button.configure(default="active")
            default_button = button
    if default_button is None:
        window.destroy()
        raise ValueError(f"Unknown default message button: {default}")
    window.protocol("WM_DELETE_WINDOW", lambda: finish(dismissed))
    window.bind("<Escape>", lambda _event: finish(dismissed))
    window.bind("<Return>", lambda _event: default_button.invoke())
    apply_popup_appearance(window)
    root.update_idletasks()
    window.update_idletasks()
    assistant = next((
        child for child in root.winfo_children()
        if getattr(child, "_prompted_bp_assistant", False) and child.winfo_viewable()
    ), None)
    anchor = assistant if assistant is not None else parent.winfo_toplevel()
    if anchor.winfo_viewable():
        x = round(anchor.winfo_rootx() + (anchor.winfo_width() - window.winfo_reqwidth()) / 2)
        y = round(anchor.winfo_rooty() + (anchor.winfo_height() - window.winfo_reqheight()) / 2)
    else:
        x = (window.winfo_screenwidth() - window.winfo_reqwidth()) // 2
        y = (window.winfo_screenheight() - window.winfo_reqheight()) // 2
    window.geometry(f"{x:+d}{y:+d}")
    window.deiconify()
    window.update_idletasks()
    if anchor.winfo_viewable():
        x += round(anchor.winfo_rootx() + anchor.winfo_width() / 2
                   - window.winfo_rootx() - window.winfo_width() / 2)
        y += round(anchor.winfo_rooty() + anchor.winfo_height() / 2
                   - window.winfo_rooty() - window.winfo_height() / 2)
        window.geometry(f"{x:+d}{y:+d}")
    window.grab_set()
    default_button.focus_set()
    try:
        window.wait_window()
    finally:
        if previous_grab is not None and previous_grab.winfo_exists():
            previous_grab.grab_set()
        if previous_focus is not None and previous_focus.winfo_exists():
            previous_focus.focus_set()
    return result


def showinfo(title, message, *, parent):
    return _show(title, message, parent=parent, buttons=(("OK", "ok"),),
                 default="ok", dismissed="ok", severity="Information")


def showwarning(title, message, *, parent):
    return _show(title, message, parent=parent, buttons=(("OK", "ok"),),
                 default="ok", dismissed="ok", severity="Warning")


def showerror(title, message, *, parent):
    return _show(title, message, parent=parent, buttons=(("OK", "ok"),),
                 default="ok", dismissed="ok", severity="Error")


def askyesno(title, message, *, parent, default="yes"):
    return _show(title, message, parent=parent, buttons=(("Yes", True), ("No", False)),
                 default=default, dismissed=False, severity="Please confirm")


def askyesnocancel(title, message, *, parent, default="yes"):
    return _show(title, message, parent=parent, buttons=(("Yes", True), ("No", False), ("Cancel", None)),
                 default=default, dismissed=None, severity="Please confirm")
