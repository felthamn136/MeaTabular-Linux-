"""Patient-controlled GP report preview and reviewed save."""

import os
import shutil
import sqlite3
import subprocess
import sys
import tempfile
from datetime import date, timedelta
from pathlib import Path
import tkinter as tk
from tkinter import filedialog, ttk

from . import themed_messagebox as messagebox

from .date_picker import DatePicker, format_custom_date
from .preview_files import PreviewLease
from .readings import measurement_warnings
from .report_data import ReportOptions, load_report_data, validate_report_options


def open_report_file(path):
    if sys.platform == "win32":
        os.startfile(str(path))
        return
    opener = shutil.which("xdg-open")
    gio = shutil.which("gio") if not opener or os.environ.get("WSL_DISTRO_NAME") else None
    if gio:
        command = [gio, "open", str(path)]
    elif opener:
        command = [opener, str(path)]
    else:
        raise OSError("Install xdg-open or gio to open the report preview.")
    with tempfile.TemporaryFile() as errors:
        try:
            subprocess.run(command, check=True, stdout=subprocess.DEVNULL, stderr=errors, timeout=15)
        except subprocess.CalledProcessError as exc:
            errors.seek(0)
            message = errors.read().decode("utf-8", errors="replace").strip()
            raise OSError(f"Could not open report preview: {message}") from exc
        except subprocess.TimeoutExpired as exc:
            raise OSError("Opening the report preview timed out.") from exc


class ReportPreviewMixin:
    report_save_title = "Save reviewed GP report"
    report_filename = "Blood Pressure GP Report.pdf"

    def preview_readings(self, data):
        return data.readings

    def preview(self):
        self.options_changed()
        try:
            from reportlab.pdfbase.pdfdoc import PDFError
            from reportlab.platypus.doctemplate import LayoutError
            from .report_pdf import build_report_pdf
        except ImportError as exc:
            messagebox.showerror(
                "Could not generate report",
                f"The PDF component is unavailable. Install the application requirements and try again.\n\n{exc}",
                parent=self,
            )
            return
        try:
            data = self.load_preview_data()
            flagged = sum(
                bool(measurement_warnings(item.systolic, item.diastolic, item.pulse))
                for item in self.preview_readings(data)
            )
            if flagged and not messagebox.askyesno(
                "Check report measurements",
                f"{flagged} measurement(s) have zero, negative, non-integer or inconsistent values. "
                "Check the originals in Measurement History. This is not a diagnosis.\n\n"
                "Continue generating the preview?",
                parent=self, default="no",
            ):
                self.status.set("Preview cancelled. Check the measurements in Measurement History.")
                return
            if self.preview_lease is None:
                self.preview_lease = PreviewLease(self.database)
            path = self.preview_lease.create()
            self.preview_files.append(path)
            self.build_preview_pdf(data, path, build_report_pdf)
            generated = path.read_bytes()
            open_report_file(path)
        except (ImportError, OSError, sqlite3.Error, ValueError, TypeError, OverflowError, PDFError, LayoutError) as exc:
            self.status.set("Preview failed. No report is ready to save.")
            messagebox.showerror("Could not generate report", str(exc), parent=self)
            return
        self.preview_bytes = generated
        self.save_button.configure(state="normal")
        self.status.set("Preview generated. Review the patient identity and all content before saving.")

    def save(self):
        if self.preview_bytes is None:
            messagebox.showerror("Preview required", "Generate and review a new preview first.", parent=self)
            return
        if not messagebox.askyesno(
            "Confirm report review",
            "Have you reviewed the preview and confirmed the patient identity and report content are correct?",
            parent=self,
        ):
            return
        filename = filedialog.asksaveasfilename(
            parent=self, title=self.report_save_title, defaultextension=".pdf",
            filetypes=(("PDF document", "*.pdf"),), initialfile=self.report_filename,
        )
        if not filename:
            return
        destination = Path(filename)
        if any(destination.resolve() == item.resolve() for item in self.preview_files):
            messagebox.showerror("Could not save report", "Choose a location other than the temporary preview.", parent=self)
            return
        temp_path = None
        try:
            fd, temp_name = tempfile.mkstemp(prefix=".MeaTabularBP-save-", suffix=".tmp", dir=destination.parent)
            temp_path = Path(temp_name)
            with os.fdopen(fd, "wb") as stream:
                stream.write(self.preview_bytes)
            os.replace(temp_path, destination)
        except OSError as exc:
            cleanup_error = ""
            if temp_path is not None:
                try:
                    temp_path.unlink(missing_ok=True)
                except OSError as cleanup:
                    cleanup_error = f"\nTemporary file could not be removed: {temp_path}\n{cleanup}"
            messagebox.showerror("Could not save report", f"{exc}{cleanup_error}", parent=self)
            return
        self.status.set("Reviewed PDF saved. Protect the file and share it securely.")
        messagebox.showinfo("Report saved", "The reviewed PDF has been saved.", parent=self)

    def cleanup_preview(self):
        try:
            failures = self.preview_lease.close() if self.preview_lease is not None else []
        except (OSError, sqlite3.Error) as exc:
            failures = [str(exc)]
        if failures:
            messagebox.showerror(
                "Could not remove temporary previews",
                "Close the PDF viewer and try again. These temporary files contain patient information:\n\n"
                + "\n".join(failures), parent=self,
            )
            return False
        return True


class ReportDialog(ReportPreviewMixin, tk.Toplevel):
    def __init__(
        self, parent, database, parse_date, center_window, calendar_icons,
        palette="Normal Vision", line_style="Straight Lines (Raw)", chart_display="Individual Measurements",
        assessment=None, *, daily_averages=True, show_ranges=True,
    ):
        super().__init__(parent)
        self.withdraw()
        self.transient(parent)
        self.title("Generate GP Report")
        self.resizable(False, False)
        self.database = database
        self.parse_date = parse_date
        self.preview_bytes = None
        self.preview_files = []
        self.preview_lease = None
        self.palette = palette
        self.line_style = line_style
        self.chart_display = chart_display
        self.daily_averages = daily_averages
        self.show_ranges = show_ranges
        self.assessment = assessment
        self.include_assessment = tk.BooleanVar(master=self, value=assessment is not None)
        self.period = tk.StringVar(master=self, value="Last 30 days")
        self.start = tk.StringVar(master=self)
        self.end = tk.StringVar(master=self)
        if assessment is not None:
            self.period.set("Custom")
            self.start.set(format_custom_date(assessment.start))
            self.end.set(format_custom_date(assessment.end))
        self.include_medications = tk.BooleanVar(master=self, value=True)
        self.include_events = tk.BooleanVar(master=self, value=True)
        self.include_notes = tk.BooleanVar(master=self, value=True)
        self.include_observations = tk.BooleanVar(master=self, value=True)
        self.include_statistics = tk.BooleanVar(master=self, value=False)
        self.status = tk.StringVar(master=self, value="Preview the report and review it before saving.")

        content = ttk.Frame(self, padding=16)
        content.pack(fill="both", expand=True)
        ttk.Label(content, text="Patient-controlled GP report", font=("TkDefaultFont", 12, "bold")).pack(anchor="w")
        ttk.Label(
            content, text="Confirm patient details in Settings before sharing. This report is not a clinical assessment.",
            wraplength=500,
        ).pack(anchor="w", pady=(8, 10))
        ttk.Label(content, text="Reporting period").pack(anchor="w")
        self.period_box = ttk.Combobox(
            content, textvariable=self.period, state="readonly", width=23,
            values=("24 Hrs (today)", "Last 7 days", "Last 30 days", "Custom"),
        )
        self.period_box.pack(anchor="w", pady=(3, 8))
        ttk.Label(
            content,
            text=f"Dashboard chart settings: {chart_display}; {palette}; "
                 f"{'daily averages' if daily_averages else 'individual readings'}; "
                 f"reference lines {'shown' if show_ranges else 'hidden'}.\n"
                 "The 30-day preset always shows daily averages. Maximum period: one year.",
            wraplength=500, justify="left",
        ).pack(anchor="w", pady=(0, 8))
        dates = ttk.Frame(content)
        dates.pack(fill="x")
        self.date_controls = []
        for column, (label, variable) in enumerate((("Custom from", self.start), ("Custom to", self.end))):
            part = ttk.Frame(dates)
            part.grid(row=0, column=column, sticky="w", padx=(0, 20))
            ttk.Label(part, text=f"{label} DD/MM/YYYY").pack(anchor="w")
            row = ttk.Frame(part)
            row.pack()
            entry = ttk.Entry(row, textvariable=variable, width=12)
            entry.pack(side="left")
            button = ttk.Button(
                row, text=f"Choose {label} date", image=(calendar_icons[0], "disabled", calendar_icons[1]),
                compound="image", width=3,
            )
            button.configure(command=lambda v=variable, anchor=button: self.open_calendar(v, anchor))
            button.pack(side="left", padx=(8, 0))
            self.date_controls.extend((entry, button))
        for label, variable in (
            ("Include medication register", self.include_medications),
            ("Include patient-reported medication events and their notes", self.include_events),
            ("Include observations", self.include_observations),
            ("Include measurement notes", self.include_notes),
            ("Include Statistics snapshot (information only)", self.include_statistics),
        ):
            ttk.Checkbutton(content, text=label, variable=variable).pack(anchor="w", pady=(8, 0))
        if assessment is not None:
            ttk.Checkbutton(
                content, text="Include reviewed home-monitoring assessment", variable=self.include_assessment,
            ).pack(anchor="w", pady=(8, 0))
            ttk.Label(
                content, text="The assessment section lists all reviewed readings, including those not selected.",
                wraplength=500,
            ).pack(anchor="w", pady=(3, 0))
        ttk.Label(content, textvariable=self.status, wraplength=500).pack(anchor="w", pady=(12, 0))
        actions = ttk.Frame(content)
        actions.pack(fill="x", pady=(14, 0))
        ttk.Button(actions, text="Preview PDF", command=self.preview, style="DashboardPrimary.TButton").pack(
            side="left", padx=(0, 8))
        self.save_button = ttk.Button(
            actions, text="Save reviewed PDF", state="disabled", command=self.save,
            style="DashboardPrimary.TButton")
        self.save_button.pack(side="left", padx=(0, 8))
        ttk.Button(actions, text="Close", command=self.close).pack(side="left")
        for variable in (
            self.period, self.start, self.end, self.include_medications, self.include_events,
            self.include_notes, self.include_observations, self.include_assessment, self.include_statistics,
        ):
            variable.trace_add("write", self.options_changed)
        self.options_changed()
        self.protocol("WM_DELETE_WINDOW", self.close)
        center_window(self, parent)
        self.grab_set()

    def options_changed(self, *_args):
        self.preview_bytes = None
        self.save_button.configure(state="disabled")
        state = "normal" if self.period.get() == "Custom" else "disabled"
        for widget in self.date_controls:
            widget.configure(state=state)
        self.status.set("Preview the report and review it before saving.")

    def open_calendar(self, variable, anchor):
        try:
            initial = self.parse_date(variable.get()) if variable.get().strip() else date.today()
        except ValueError as exc:
            messagebox.showerror("Invalid date", str(exc), parent=self)
            return
        picker = DatePicker(self, initial, lambda selected: variable.set(format_custom_date(selected)), anchor)
        picker.window.bind(
            "<Destroy>",
            lambda event: self.grab_set() if event.widget is picker.window and self.winfo_exists() else None,
            add="+",
        )

    def selected_options(self):
        period = self.period.get()
        today = date.today()
        if period == "Custom":
            start, end = self.parse_date(self.start.get()), self.parse_date(self.end.get())
            chart_period = "Custom"
        elif period == "24 Hrs (today)":
            start, end = today, today
            chart_period = "24 Hrs"
        elif period in ("Last 7 days", "Last 30 days"):
            days = 7 if period == "Last 7 days" else 30
            start, end = today - timedelta(days=days - 1), today
            chart_period = "7 Days" if days == 7 else "30 Days"
        else:
            raise ValueError("Choose a valid reporting period.")
        options = ReportOptions(
            start, end, self.include_medications.get(), self.include_events.get(), self.include_notes.get(),
            self.include_observations.get(), chart_period, self.palette, self.line_style, self.chart_display,
            self.assessment if self.include_assessment.get() else None,
            daily_averages=self.daily_averages, show_ranges=self.show_ranges,
            include_statistics=self.include_statistics.get(),
        )
        validate_report_options(options)
        return options

    def load_preview_data(self):
        return load_report_data(self.database, self.selected_options())

    def build_preview_pdf(self, data, path, build_report_pdf):
        build_report_pdf(data, path)

    def close(self):
        if not self.cleanup_preview():
            return False
        self.grab_release()
        self.destroy()
        return True
