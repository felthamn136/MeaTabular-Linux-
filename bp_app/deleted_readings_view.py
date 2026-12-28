"""Restore readings removed from Measurement History."""

import sqlite3
import tkinter as tk
from datetime import datetime
from tkinter import ttk

from . import themed_messagebox as messagebox

from .deleted_readings import list_deleted_readings, restore_reading


class DeletedReadingsDialog(tk.Toplevel):
    def __init__(self, parent, database, center_window, restored):
        super().__init__(parent)
        self.withdraw()
        self.transient(parent)
        self.title("Recently Deleted")
        self.database = database
        self.restored = restored

        content = ttk.Frame(self, padding=16)
        content.pack(fill="both", expand=True)
        ttk.Label(
            content,
            text="Select a reading to restore it, its note, and its original session assignment. "
                 "Deleted readings are retained until restored.",
            wraplength=680, justify="left",
        ).pack(anchor="w", pady=(0, 8))
        container = ttk.Frame(content)
        container.pack(fill="both", expand=True)
        self.table = ttk.Treeview(
            container, columns=("date", "pressure", "pulse", "deleted"), show="headings", selectmode="browse",
            height=8,
        )
        for field, heading, width in (
            ("date", "Measurement date and time", 190), ("pressure", "BP (mmHg)", 120),
            ("pulse", "Pulse (bpm)", 100), ("deleted", "Deleted (UTC)", 190),
        ):
            self.table.heading(field, text=heading)
            self.table.column(field, width=width, minwidth=width, anchor="center")
        scrollbar = ttk.Scrollbar(container, orient="vertical", command=self.table.yview)
        self.table.configure(yscrollcommand=scrollbar.set)
        self.table.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")
        actions = ttk.Frame(content)
        actions.pack(fill="x", pady=(10, 0))
        self.restore_button = ttk.Button(
            actions, text="Restore selected", command=self.restore, style="DashboardPrimary.TButton")
        self.restore_button.pack(side="left", padx=(0, 8))
        ttk.Button(actions, text="Refresh", command=self.refresh).pack(side="left", padx=(0, 8))
        ttk.Button(actions, text="Close", command=self.destroy).pack(side="left")
        self.status = tk.StringVar(master=self)
        ttk.Label(content, textvariable=self.status).pack(anchor="w", pady=(8, 0))
        self.refresh()
        center_window(self, parent)
        self.grab_set()

    def refresh(self):
        try:
            readings = list_deleted_readings(self.database)
            rows = [
                (str(reading_id), (
                    datetime.strptime(timestamp, "%Y-%m-%d %H:%M:%S").strftime("%d/%m/%Y %H:%M:%S"),
                    f"{systolic}/{diastolic}", str(pulse), deleted.replace("T", " ").removesuffix("Z"),
                ))
                for reading_id, timestamp, systolic, diastolic, pulse, deleted in readings
            ]
        except (OSError, sqlite3.Error, ValueError) as exc:
            self.status.set("Could not load deleted readings. Retry refresh.")
            messagebox.showerror("Could not load deleted readings", str(exc), parent=self)
            return False
        self.table.delete(*self.table.get_children())
        for reading_id, values in rows:
            self.table.insert("", "end", iid=reading_id, values=values)
        self.status.set(f"{len(rows)} deleted reading(s).")
        return True

    def restore(self):
        selected = self.table.selection()
        if not selected:
            messagebox.showerror("Could not restore reading", "Select a deleted reading first.", parent=self)
            return
        try:
            restore_reading(self.database, int(selected[0]))
        except (OSError, sqlite3.Error, ValueError) as exc:
            messagebox.showerror("Could not restore reading", str(exc), parent=self)
            return
        self.restored()
        if self.refresh():
            self.status.set("Reading restored.")
