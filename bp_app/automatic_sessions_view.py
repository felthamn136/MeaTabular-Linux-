"""Editable Bluetooth session-assignment settings."""

import sqlite3
import tkinter as tk
from tkinter import ttk

from . import themed_messagebox as messagebox

from .automatic_sessions import AutomaticSessionSettings, load_settings, save_settings
from .dashboard import WrappingFrame


class AutomaticSessionEditor(ttk.LabelFrame):
    def __init__(self, parent, database):
        super().__init__(parent, text="Bluetooth session assignment", padding=8, style="SettingsCard.TLabelframe")
        self.database = database
        self.snapshot = None
        self.loaded = False
        self.enabled = tk.BooleanVar(master=self, value=False)
        self.wake_time = tk.StringVar(master=self)
        self.bed_time = tk.StringVar(master=self)
        self.status = tk.StringVar(master=self, value="Open Device Setup to load Bluetooth session settings.")

        self.enabled_control = ttk.Checkbutton(
            self, text="Automatically assign new Bluetooth readings", variable=self.enabled,
            style="DashboardCard.TCheckbutton", state="disabled",
        )
        self.enabled_control.pack(anchor="w")
        row = WrappingFrame(self, style="DashboardCard.TFrame", gap=8)
        row.pack(fill="x", pady=(5, 0))
        self.entries = []
        for label, variable in (("Wake (HH:MM):", self.wake_time), ("Bed (HH:MM):", self.bed_time)):
            group = ttk.Frame(row, style="DashboardCard.TFrame")
            ttk.Label(group, text=label, style="DashboardMuted.TLabel").pack(side="left", padx=(0, 5))
            entry = ttk.Entry(group, textvariable=variable, width=8, state="disabled")
            entry.pack(side="left")
            self.entries.append(entry)
            row.add(group)
        self.save_button = ttk.Button(row, text="Save", command=self.save,
                                      style="DashboardPrimary.TButton", state="disabled")
        row.add(self.save_button)
        status_label = ttk.Label(self, textvariable=self.status, style="DashboardCard.TLabel", justify="left")
        status_label.pack(fill="x", pady=(5, 0))
        self.bind("<Configure>", lambda event: status_label.configure(
            wraplength=max(1, event.width - 18)), add="+")

    def is_dirty(self):
        if not self.loaded:
            return False
        saved = self.snapshot
        current = (self.enabled.get(), self.wake_time.get(), self.bed_time.get())
        return current != ((saved.enabled, saved.wake_time, saved.bed_time) if saved else (False, "", ""))

    def reload(self):
        try:
            snapshot = load_settings(self.database)
        except (OSError, sqlite3.Error, ValueError) as exc:
            self.status.set("Could not load Bluetooth settings; reopen Device Setup to retry.")
            messagebox.showerror("Could not load Bluetooth settings", str(exc), parent=self.winfo_toplevel())
            return False
        self.snapshot = snapshot
        self.enabled.set(snapshot.enabled if snapshot else False)
        self.wake_time.set(snapshot.wake_time if snapshot else "")
        self.bed_time.set(snapshot.bed_time if snapshot else "")
        self.loaded = True
        for control in (self.enabled_control, *self.entries, self.save_button):
            control.configure(state="normal")
        self.status.set("Bluetooth settings loaded." if snapshot else "Automatic assignment is off.")
        return True

    def save(self):
        if not self.loaded:
            messagebox.showerror("Could not save Bluetooth settings", "Load settings first.", parent=self.winfo_toplevel())
            return False
        try:
            settings = AutomaticSessionSettings(
                self.enabled.get(), self.wake_time.get().strip(), self.bed_time.get().strip()
            )
            self.snapshot = save_settings(self.database, self.snapshot, settings)
        except (OSError, sqlite3.Error, ValueError) as exc:
            self.status.set("Could not save Bluetooth settings; your entries have been kept.")
            messagebox.showerror("Could not save Bluetooth settings", str(exc), parent=self.winfo_toplevel())
            return False
        self.wake_time.set(self.snapshot.wake_time)
        self.bed_time.set(self.snapshot.bed_time)
        self.status.set("Bluetooth settings saved.")
        return True

    def confirm_changes(self):
        if not self.is_dirty():
            return True
        choice = messagebox.askyesnocancel(
            "Unsaved Bluetooth settings",
            "Save changes to Bluetooth session settings?\n\nYes: save. No: discard. Cancel: keep editing.",
            parent=self.winfo_toplevel(),
        )
        if choice is None:
            return False
        return self.save() if choice else self.reload()
