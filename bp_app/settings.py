"""Editable personal target settings."""

import sqlite3
import tkinter as tk
from datetime import datetime
from pathlib import Path
from tkinter import filedialog, ttk

from . import themed_messagebox as messagebox

from .dashboard import CHART_PALETTES, WrappingFrame
from .gp_details_view import GPDetailsEditor
from .personal_details_view import PersonalDetailsEditor
from .paths import create_user_backup
from .scrolling import bind_canvas_scrolling
from .targets import TargetConflictError, load_targets, parse_targets, save_targets


def age_reference(age_text):
    value = age_text.strip()
    if not value.isascii() or not value.isdecimal() or len(value) > 3 or int(value) < 18:
        raise ValueError("Enter an adult age in whole years (18 to 999).")
    if int(value) < 80:
        group, home_systolic, clinic_systolic = "18 to 79", 135, 140
    else:
        group, home_systolic, clinic_systolic = "80 and over", 145, 150
    return (
        f"NICE NG136: For adults aged {group} with hypertension, general targets when monitoring "
        f"response to treatment are:\n"
        f"Home average: systolic below {home_systolic} AND diastolic below 85 mmHg.\n"
        f"Clinic: systolic below {clinic_systolic} AND diastolic below 90 mmHg.\n\n"
        "These are not diagnostic thresholds or personal advice. Individual targets may differ, "
        "including with frailty, other conditions or pregnancy. Discuss your target with your clinician."
    )


class Settings(ttk.Frame):
    def __init__(self, parent, database, dark_mode, change_appearance, brand_image, *,
                 accessibility_choice, accessibility_status, change_accessibility):
        super().__init__(parent, padding=8, style="Dashboard.TFrame")
        self.database = database
        self.snapshot = None
        self.values = tuple(tk.StringVar(master=self) for _ in range(2))
        self.status = tk.StringVar(master=self, value="Open Settings to load agreed values.")
        self.legacy_status = tk.StringVar(master=self)

        self.canvas = tk.Canvas(self, highlightthickness=0, background="#f3f6fa")
        scrollbar = ttk.Scrollbar(self, orient="vertical", command=self.canvas.yview)
        self.canvas.configure(yscrollcommand=scrollbar.set)
        scrollbar.pack(side="right", fill="y")
        self.canvas.pack(side="left", fill="both", expand=True)
        content = ttk.Frame(self.canvas, style="Dashboard.TFrame")
        window = self.canvas.create_window(0, 0, window=content, anchor="nw")
        self.canvas.bind("<Configure>", lambda event: self.canvas.itemconfigure(window, width=event.width))
        content.bind("<Configure>", lambda _event: self.canvas.configure(scrollregion=self.canvas.bbox("all")))

        appearance = ttk.Frame(content, padding=8, style="DashboardCard.TFrame")
        appearance.pack(fill="x", pady=(0, 8))
        self.dark_mode = tk.BooleanVar(master=self, value=dark_mode)
        appearance_controls = WrappingFrame(appearance, style="DashboardCard.TFrame", gap=12)
        appearance_controls.pack(fill="x")
        self.dark_mode_button = ttk.Checkbutton(
            appearance_controls, text="Dark mode", variable=self.dark_mode,
            command=lambda: change_appearance(self.dark_mode), style="DashboardCard.TCheckbutton",
        )
        appearance_controls.add(self.dark_mode_button)
        accessibility_group = ttk.Frame(appearance_controls, style="DashboardCard.TFrame")
        ttk.Label(accessibility_group, text="Chart accessibility", style="DashboardMuted.TLabel").pack(
            side="left", padx=(0, 5)
        )
        self.accessibility = ttk.Combobox(
            accessibility_group, textvariable=accessibility_choice, values=tuple(CHART_PALETTES),
            state="readonly", width=15,
        )
        self.accessibility.pack(side="left")
        self.accessibility.bind("<<ComboboxSelected>>", change_accessibility)
        appearance_controls.add(accessibility_group)
        self.backup_button = ttk.Button(appearance_controls, text="Back up database...", command=self.backup,
                                        style="Dashboard.TButton")
        appearance_controls.add(self.backup_button)
        accessibility_message = ttk.Label(
            appearance, textvariable=accessibility_status, style="DashboardCard.TLabel", justify="left",
        )
        accessibility_message.pack(fill="x")
        appearance.bind("<Configure>", lambda event: accessibility_message.configure(
            wraplength=max(1, event.width - 18)), add="+")

        self.personal_details = PersonalDetailsEditor(content, database)
        self.personal_details.pack(fill="x", pady=(0, 8))
        self.lower = ttk.Frame(content, style="Dashboard.TFrame")
        self.lower.pack(fill="x")
        self.lower.columnconfigure(0, weight=1, uniform="settings")
        self.lower.columnconfigure(1, weight=1, uniform="settings")
        self.gp_details = GPDetailsEditor(self.lower, database)
        self.gp_details.grid(row=0, column=0, sticky="new", padx=(0, 8))
        self.right = ttk.Frame(self.lower, style="Dashboard.TFrame")
        self.right.grid(row=0, column=1, sticky="new")
        self.compact = None
        self.lower.bind("<Configure>", self.reflow, add="+")
        targets = ttk.LabelFrame(self.right, text="Agreed blood pressure values", padding=8,
                                 style="SettingsCard.TLabelframe")
        targets.pack(fill="x")
        target_guidance = ttk.Label(
            targets, text="Enter the systolic and diastolic values agreed with your clinician. No defaults are set.",
            style="DashboardMuted.TLabel", justify="left",
        )
        target_guidance.grid(row=0, column=0, columnspan=2, sticky="ew", pady=(0, 5))
        self.entries = []
        for row, (label, variable) in enumerate(zip(
            ("Agreed systolic (mmHg)", "Agreed diastolic (mmHg)"),
            self.values,
        ), start=1):
            ttk.Label(targets, text=label, style="DashboardMuted.TLabel").grid(
                row=row, column=0, sticky="w", padx=(0, 16), pady=2)
            entry = ttk.Entry(targets, textvariable=variable, width=12, state="disabled")
            entry.grid(row=row, column=1, sticky="w", pady=2)
            self.entries.append(entry)
        legacy_label = ttk.Label(targets, textvariable=self.legacy_status, style="DashboardMuted.TLabel",
                                 justify="left")
        legacy_label.grid(row=3, column=0, columnspan=2, sticky="ew", pady=(5, 0))
        actions = ttk.Frame(targets, style="DashboardCard.TFrame")
        actions.grid(row=4, column=0, columnspan=2, sticky="w", pady=(5, 0))
        self.save_button = ttk.Button(actions, text="Save Values", command=self.save, state="disabled",
                                      style="DashboardPrimary.TButton")
        self.save_button.pack(side="left", padx=(0, 8))
        self.cancel_button = ttk.Button(actions, text="Cancel Changes", command=self.reload, state="disabled",
                                        style="Dashboard.TButton")
        self.cancel_button.pack(side="left", padx=(0, 8))
        self.reload_button = ttk.Button(actions, text="Reload Values", command=self.reload, style="Dashboard.TButton")
        self.reload_button.pack(side="left")
        target_status = ttk.Label(targets, textvariable=self.status, style="DashboardCard.TLabel", justify="left")
        target_status.grid(row=5, column=0, columnspan=2, sticky="ew", pady=(10, 0))
        targets.columnconfigure(1, weight=1)
        targets.bind("<Configure>", lambda event: (
            target_guidance.configure(wraplength=max(1, event.width - 18)),
            legacy_label.configure(wraplength=max(1, event.width - 18)),
            target_status.configure(wraplength=max(1, event.width - 18)),
        ), add="+")
        for variable in self.values:
            variable.trace_add("write", self.values_changed)

        reference = ttk.LabelFrame(self.right, text="Age-based guidance (information only)", padding=8,
                                   style="SettingsCard.TLabelframe")
        reference.pack(fill="x", pady=(8, 0))
        self.reference_age = tk.StringVar(master=self)
        self.reference_text = tk.StringVar(
            master=self,
            value="Enter an adult age to see general NICE treatment-monitoring guidance. "
                  "It will not change your agreed values.",
        )
        ttk.Label(reference, text="Age in years", style="DashboardMuted.TLabel").grid(row=0, column=0, sticky="w")
        self.reference_age_entry = ttk.Entry(reference, textvariable=self.reference_age, width=8)
        self.reference_age_entry.grid(row=0, column=1, sticky="w", padx=8)
        self.reference_button = ttk.Button(reference, text="Show guidance", command=self.show_age_reference,
                                           style="Dashboard.TButton")
        self.reference_button.grid(row=0, column=2, sticky="w")
        reference_label = ttk.Label(reference, textvariable=self.reference_text, style="DashboardCard.TLabel",
                                    justify="left")
        reference_label.grid(row=1, column=0, columnspan=3, sticky="ew", pady=(6, 0))
        source = ttk.Label(reference, text="Source: nice.org.uk/guidance/ng136", style="DashboardMuted.TLabel")
        source.grid(row=2, column=0, columnspan=3, sticky="w", pady=(5, 0))
        reference.bind("<Configure>", lambda event: reference_label.configure(
            wraplength=max(1, event.width - 18)), add="+")
        self.reference_age.trace_add("write", self.clear_age_reference)

        bind_canvas_scrolling(self.canvas, content)

    def clear_age_reference(self, *_):
        self.reference_text.set("Select Show guidance after entering an adult age. Agreed values are unchanged.")

    def show_age_reference(self):
        try:
            guidance = age_reference(self.reference_age.get())
        except ValueError as exc:
            messagebox.showerror("Could not show age guidance", str(exc), parent=self.winfo_toplevel())
            return
        self.reference_text.set(guidance)

    def reflow(self, event):
        compact = event.width < 1050
        if compact == self.compact:
            return
        self.compact = compact
        self.lower.columnconfigure(1, weight=0 if compact else 1, uniform="" if compact else "settings")
        self.gp_details.grid_configure(row=1 if compact else 0, column=0,
                                       padx=(0, 0) if compact else (0, 8),
                                       pady=(8, 0) if compact else (0, 0))
        self.right.grid_configure(row=0, column=0 if compact else 1, pady=(0, 0))

    def backup(self):
        filename = filedialog.asksaveasfilename(
            parent=self.winfo_toplevel(), title="Create a database backup",
            defaultextension=".sqlite3", filetypes=(("SQLite database", "*.sqlite3"),),
            initialfile=f"readings-backup-{datetime.now():%Y%m%d-%H%M%S}.sqlite3",
        )
        if not filename:
            return False
        try:
            create_user_backup(self.database, Path(filename))
        except (OSError, sqlite3.Error, ValueError) as exc:
            messagebox.showerror("Could not create database backup", str(exc), parent=self.winfo_toplevel())
            return False
        messagebox.showinfo(
            "Database backup created",
            "The backup was checked successfully. It contains unencrypted health data; "
            "store it securely, preferably on separate storage.",
            parent=self.winfo_toplevel(),
        )
        return True

    def is_dirty(self):
        if self.snapshot is None:
            return False
        saved = self.snapshot.targets.values() if self.snapshot.targets is not None else ("", "")
        return tuple(variable.get() for variable in self.values) != tuple(str(value) for value in saved)

    def update_buttons(self):
        dirty = self.is_dirty()
        self.save_button.configure(state="normal" if dirty else "disabled")
        self.cancel_button.configure(state="normal" if dirty else "disabled")
        self.reload_button.configure(state="disabled" if dirty else "normal")

    def values_changed(self, *_):
        self.update_buttons()
        if self.snapshot is not None:
            if self.is_dirty():
                self.status.set("Unsaved changes.")
            else:
                self.status.set("Agreed values saved." if self.snapshot.targets is not None else "No agreed values saved yet.")

    def set_snapshot(self, snapshot):
        self.snapshot = snapshot
        values = snapshot.targets.values() if snapshot.targets is not None else ("", "")
        for variable, value in zip(self.values, values):
            variable.set(str(value))
        for entry in self.entries:
            entry.configure(state="normal")
        self.update_buttons()
        self.status.set("Agreed values saved." if snapshot.targets is not None else "No agreed values saved yet.")
        if snapshot.legacy_ranges is not None:
            sys_low, sys_high, dia_low, dia_high = snapshot.legacy_ranges
            self.legacy_status.set(
                f"Previously saved ranges: systolic {sys_low}-{sys_high}, diastolic {dia_low}-{dia_high} mmHg. "
                "These were not automatically converted to agreed values."
            )
        else:
            self.legacy_status.set("")

    def reload(self):
        try:
            snapshot = load_targets(self.database)
        except (OSError, sqlite3.Error, ValueError) as exc:
            if not self.is_dirty():
                self.snapshot = None
                for entry in self.entries:
                    entry.configure(state="disabled")
            self.update_buttons()
            self.status.set("Could not load agreed values; any unsaved entries have been kept.")
            messagebox.showerror("Could not load agreed values", str(exc), parent=self.winfo_toplevel())
            return False
        self.set_snapshot(snapshot)
        return True

    def open(self):
        self.personal_details.reload()
        self.gp_details.reload()
        self.reload()

    def save(self):
        if self.snapshot is None:
            messagebox.showerror("Could not save agreed values", "Load the values first.", parent=self.winfo_toplevel())
            return False
        try:
            targets = parse_targets(variable.get() for variable in self.values)
            snapshot = save_targets(self.database, self.snapshot, targets)
        except (OSError, sqlite3.Error, ValueError, TargetConflictError) as exc:
            self.status.set("Could not save agreed values; your entries have been kept.")
            messagebox.showerror("Could not save agreed values", str(exc), parent=self.winfo_toplevel())
            return False
        self.set_snapshot(snapshot)
        return True

    def confirm_changes(self):
        if self.is_dirty():
            choice = messagebox.askyesnocancel(
                "Unsaved agreed values",
                "Save changes to your agreed values?\n\nYes: save. No: discard. Cancel: keep editing.",
                parent=self.winfo_toplevel(),
            )
            if choice is None:
                return False
            if choice:
                if not self.save():
                    return False
            else:
                self.set_snapshot(self.snapshot)
        return self.personal_details.confirm_changes() and self.gp_details.confirm_changes()
