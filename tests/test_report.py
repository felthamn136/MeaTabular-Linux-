import gc
import re
import subprocess
import sys
import tempfile
import tkinter as tk
import unittest
from contextlib import closing
from dataclasses import replace
from datetime import date, datetime
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from reportlab.platypus import Image, Paragraph, Table
from reportlab.lib import colors

from bp_app.automatic_sessions import AutomaticSessionSettings, load_settings, save_settings
from bp_app.assessment_report_pdf import assessment_chart_data, build_assessment_report_pdf
from bp_app.dashboard import DASHBOARD_NORMAL_PALETTE
from bp_app.deleted_readings import delete_reading, list_deleted_readings, reading_to_delete, restore_reading
from bp_app.display import ReadingDisplay, center_window, create_calendar_icon, parse_custom_date
from bp_app.csv_import import ImportReading, ImportRow, save_import
from bp_app.gp_details import GPDetails, GPDetailsSnapshot, save_gp_details
from bp_app.home_assessment import AssessmentReading, build_assessment, load_assessment_readings
from bp_app.medications import EventInput, MedicationInput, load_medication_workspace, save_medication, save_medication_event
from bp_app.manual_entry import ManualMeasurement, save_manual_measurements
from bp_app.notes import load_note, save_note
from bp_app.personal_details import PersonalDetails, PersonalDetailsSnapshot, save_personal_details
from bp_app.preview_files import PreviewLease, cleanup_abandoned_previews, preview_root
from bp_app.report_chart import AssessmentChart, PDFChartCanvas, PDFStatisticsCanvas, StatisticsSnapshot, report_chart_data
from bp_app.report_data import ReportEvent, ReportOptions, earliest_report_date, load_report_data
from bp_app.report_pdf import ReadingChart, build_report_pdf, register_report_fonts, rounded_average
from bp_app.report_view import ReportDialog, open_report_file
from bp_app.schema import connect_database
from bp_app.sessions import assign_readings, create_session
from bp_app.storage import archive_readings
from bp_app.targets import Targets, load_targets, save_targets


PATIENT = PersonalDetails("Example Patient", "1980-01-02", "1 Example Street", "", "Exampletown", "", "AA1 1AA", "01234", "", "123", "")
GP = GPDetails("Dr Example", "Example Practice", "", "", "", "", "", "", "")
OPTIONS = ReportOptions(date(2026, 1, 1), date(2026, 1, 2), True, True, True, True)


class ReportOpenerTests(unittest.TestCase):
    def test_wsl_prefers_gio_to_open_the_linux_default_viewer(self):
        with (
            patch("bp_app.report_view.sys.platform", "linux"),
            patch.dict("bp_app.report_view.os.environ", {"WSL_DISTRO_NAME": "Ubuntu"}),
            patch("bp_app.report_view.shutil.which", side_effect=["/usr/bin/xdg-open", "/usr/bin/gio"]),
            patch("bp_app.report_view.subprocess.run") as run,
        ):
            open_report_file(Path("/tmp/example report.pdf"))
        self.assertEqual(run.call_args.args[0], ["/usr/bin/gio", "open", "/tmp/example report.pdf"])
        self.assertEqual(run.call_args.kwargs["stdout"], subprocess.DEVNULL)
        self.assertNotEqual(run.call_args.kwargs["stderr"], subprocess.PIPE)

    def test_other_linux_uses_xdg_open_when_available(self):
        with (
            patch("bp_app.report_view.sys.platform", "linux"),
            patch.dict("bp_app.report_view.os.environ", {"WSL_DISTRO_NAME": ""}),
            patch("bp_app.report_view.shutil.which", return_value="/usr/bin/xdg-open"),
            patch("bp_app.report_view.subprocess.run") as run,
        ):
            open_report_file(Path("/tmp/example report.pdf"))
        self.assertEqual(run.call_args.args[0], ["/usr/bin/xdg-open", "/tmp/example report.pdf"])

    def test_linux_uses_gio_if_xdg_open_is_unavailable(self):
        with (
            patch("bp_app.report_view.sys.platform", "linux"),
            patch("bp_app.report_view.shutil.which", side_effect=[None, "/usr/bin/gio"]),
            patch("bp_app.report_view.subprocess.run") as run,
        ):
            open_report_file(Path("/tmp/example report.pdf"))
        self.assertEqual(run.call_args.args[0], ["/usr/bin/gio", "open", "/tmp/example report.pdf"])

    def test_missing_opener_and_failed_open_are_reported(self):
        with (
            patch("bp_app.report_view.sys.platform", "linux"),
            patch("bp_app.report_view.shutil.which", return_value=None),
            self.assertRaisesRegex(OSError, "Install xdg-open or gio"),
        ):
            open_report_file(Path("/tmp/report.pdf"))
        def fail_with_error(*args, **kwargs):
            kwargs["stderr"].write(b"No viewer")
            raise subprocess.CalledProcessError(1, args[0])

        with (
            patch("bp_app.report_view.sys.platform", "linux"),
            patch("bp_app.report_view.shutil.which", return_value="/usr/bin/xdg-open"),
            patch("bp_app.report_view.subprocess.run", side_effect=fail_with_error),
            self.assertRaisesRegex(OSError, "No viewer"),
        ):
            open_report_file(Path("/tmp/report.pdf"))


class BundledReportFontTests(unittest.TestCase):
    def test_appimage_uses_bundled_dejavu_fonts(self):
        with (
            patch("bp_app.report_pdf.sys.platform", "linux"),
            patch.dict("bp_app.report_pdf.os.environ", {"MEATABULAR_APPIMAGE_ROOT": "/appimage"}),
            patch("bp_app.report_pdf.Path.is_file", return_value=True),
            patch("bp_app.report_pdf.pdfmetrics.getRegisteredFontNames", return_value=[]),
            patch("bp_app.report_pdf.pdfmetrics.registerFont"),
            patch("bp_app.report_pdf.pdfmetrics.registerFontFamily"),
            patch("bp_app.report_pdf.TTFont") as font,
        ):
            register_report_fonts()
        self.assertEqual(
            [call.args[1] for call in font.call_args_list],
            ["/appimage/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
             "/appimage/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"],
        )


class ReportTests(unittest.TestCase):
    def setUp(self):
        self.addCleanup(gc.collect)
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.database = Path(self.folder.name) / "readings.sqlite3"

    def populate(self):
        save_personal_details(self.database, PersonalDetailsSnapshot(None, None), PATIENT)
        save_gp_details(self.database, GPDetailsSnapshot(None, None), GP)
        save_targets(self.database, load_targets(self.database), Targets(140, 90))
        archive_readings(self.database, [
            ("2025-12-31 23:59:59", "119", "70", "60", "0", "0"),
            ("2026-01-01 00:00:00", "120", "71", "61", "0", "1"),
            ("2026-01-02 23:59:59", "121", "72", "62", "1", "0"),
            ("2026-01-03 00:00:00", "122", "73", "63", "0", "0"),
        ])
        session = create_session(self.database, "2025-12-31", "evening")
        assign_readings(self.database, session, ("2025-12-31 23:59:59", "2026-01-01 00:00:00"))
        note = load_note(self.database, "2026-01-01 00:00:00")
        save_note(self.database, note, "Sensitive measurement note")
        save_medication(self.database, MedicationInput("Example drug", "5 mg", "daily", "", "", "active"))
        medication = load_medication_workspace(self.database)[0][0]
        save_medication_event(self.database, medication, EventInput("2026-01-02", "unsure", "", "Sensitive event note"))
        medication = load_medication_workspace(self.database)[0][0]
        save_medication_event(self.database, medication, EventInput("2026-01-03", "taken", "", "Outside period"))

    def test_overnight_assessment_requires_report_to_include_measurement_date(self):
        self.populate()
        save_settings(self.database, load_settings(self.database), AutomaticSessionSettings(True, "18:00", "10:00"))
        archive_readings(self.database, [
            ("2026-01-02 18:30:00", 120, 80, 70, 0, 0),
            ("2026-01-03 08:00:00", 120, 80, 70, 0, 0),
        ])
        candidates = load_assessment_readings(self.database, OPTIONS.start, OPTIONS.end)
        assessment = build_assessment(OPTIONS.start, OPTIONS.end, candidates, [r.timestamp for r in candidates])
        with self.assertRaisesRegex(ValueError, "Extend the report period"):
            load_report_data(self.database, replace(OPTIONS, assessment=assessment))
        report = load_report_data(self.database, replace(OPTIONS, end=date(2026, 1, 3), assessment=assessment))
        self.assertIn(datetime(2026, 1, 3, 8), [r.timestamp for r in report.readings])

    def test_abandoned_previews_are_cleaned_without_touching_live_or_unrelated_files(self):
        script = (
            "import os,sys; from pathlib import Path; "
            "from bp_app.preview_files import PreviewLease; "
            "lease=PreviewLease(Path(sys.argv[1])); "
            "lease.create().write_bytes(b'synthetic preview'); os._exit(23)"
        )
        child = subprocess.run([sys.executable, "-c", script, str(self.database)], check=False)
        self.assertEqual(child.returncode, 23)
        root = preview_root(self.database)
        abandoned = next(root.iterdir())
        self.assertEqual(len(list(abandoned.glob("report-*.pdf"))), 1)
        live = PreviewLease(self.database)
        live_file = live.create()
        live_file.write_bytes(b"live preview")
        unrelated = root / "unrelated.pdf"
        unrelated.write_bytes(b"do not remove")
        try:
            self.assertEqual(cleanup_abandoned_previews(self.database), [])
            self.assertFalse(abandoned.exists())
            self.assertEqual(live_file.read_bytes(), b"live preview")
            self.assertEqual(unrelated.read_bytes(), b"do not remove")
        finally:
            self.assertEqual(live.close(), [])

    def test_failed_abandoned_preview_cleanup_is_reported_and_can_be_retried(self):
        lease = PreviewLease(self.database)
        preview = lease.create()
        preview.write_bytes(b"synthetic preview")
        lease.connection.close()
        with patch("bp_app.preview_files._remove_previews", return_value=["preview is locked"]):
            self.assertEqual(cleanup_abandoned_previews(self.database), ["preview is locked"])
        self.assertTrue(preview.exists())
        self.assertEqual(cleanup_abandoned_previews(self.database), [])
        self.assertFalse(preview.exists())

    def test_preview_in_another_running_process_is_not_removed(self):
        script = (
            "import sys; from pathlib import Path; "
            "from bp_app.preview_files import PreviewLease; "
            "lease=PreviewLease(Path(sys.argv[1])); preview=lease.create(); "
            "preview.write_bytes(b'active'); print(preview,flush=True); "
            "input(); sys.exit(bool(lease.close()))"
        )
        child = subprocess.Popen(
            [sys.executable, "-c", script, str(self.database)],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
        )
        try:
            path = Path(child.stdout.readline().strip())
            self.assertTrue(path.is_file())
            self.assertEqual(cleanup_abandoned_previews(self.database), [])
            self.assertEqual(path.read_bytes(), b"active")
        finally:
            _, errors = child.communicate(input="\n", timeout=15)
        self.assertEqual(child.returncode, 0, errors)
        self.assertFalse(path.exists())

    def test_incomplete_lease_does_not_silently_leave_a_preview(self):
        lease = PreviewLease(self.database)
        preview = lease.create()
        preview.write_bytes(b"synthetic preview")
        lease.connection.close()
        (lease.directory / "ready").unlink()
        failures = cleanup_abandoned_previews(self.database)
        self.assertIn("preview lease is incomplete", failures[0])
        self.assertTrue(preview.exists())

    def test_preview_removed_by_another_cleanup_does_not_raise(self):
        lease = PreviewLease(self.database)
        preview = lease.create()
        lease.connection.close()
        with patch("bp_app.preview_files._is_reparse_point", side_effect=[False, FileNotFoundError()]):
            self.assertEqual(cleanup_abandoned_previews(self.database), [])
        self.assertTrue(preview.exists())
        self.assertEqual(cleanup_abandoned_previews(self.database), [])

    def test_requires_valid_patient_identity(self):
        with self.assertRaisesRegex(ValueError, "personal details"):
            load_report_data(self.database, OPTIONS)
        save_personal_details(self.database, PersonalDetailsSnapshot(None, None), PATIENT)
        with closing(connect_database(self.database)) as connection:
            connection.execute("UPDATE personal_details SET date_of_birth = '2999-01-01', revision = ?", ("b" * 32,))
            connection.commit()
        with self.assertRaises(ValueError):
            load_report_data(self.database, OPTIONS)

    def test_inclusive_dates_explicit_sessions_and_optional_data(self):
        self.populate()
        data = load_report_data(self.database, OPTIONS)
        self.assertEqual([r.systolic for r in data.readings], [120, 121])
        self.assertEqual(data.sessions[0].period, "evening")
        self.assertEqual([r.systolic for r in data.sessions[0].readings], [120])
        self.assertIsNone(data.readings[1].session_id)
        self.assertEqual(data.readings[0].note, "Sensitive measurement note")
        self.assertEqual([e.event.reported_status for e in data.events], ["unsure"])
        self.assertEqual(data.events[0].event.notes, "Sensitive event note")
        excluded = load_report_data(self.database, replace(OPTIONS, include_medications=False, include_events=False, include_notes=False))
        self.assertEqual((excluded.medications, excluded.events), ((), ()))
        self.assertTrue(all(not r.note for r in excluded.readings))
        events_only = load_report_data(self.database, replace(OPTIONS, include_medications=False))
        self.assertEqual(events_only.medications, ())
        self.assertEqual(events_only.events[0].medication_name, "Example drug")
        with self.assertRaises(ValueError):
            load_report_data(self.database, replace(OPTIONS, start=date(2026, 1, 3)))

    def test_session_results_distinguish_single_readings_and_averages_in_report_period(self):
        self.populate()
        archive_readings(self.database, [("2026-01-02 12:00:00", 131, 82, 72, 0, 0)])
        session = create_session(self.database, "2026-01-02", "morning")
        assign_readings(self.database, session, ("2026-01-02 12:00:00", "2026-01-02 23:59:59"))
        create_session(self.database, "2026-01-02", "evening")
        data = load_report_data(self.database, OPTIONS)
        with patch("bp_app.report_pdf.BaseDocTemplate.build") as build:
            build_report_pdf(data, Path(self.folder.name) / "unused.pdf")
        story = build.call_args.args[0]
        self.assertTrue(any(
            isinstance(item, Paragraph)
            and "Counts and results use only assigned measurements dated within the reporting period" in item.getPlainText()
            for item in story
        ))
        session_table = next(
            item for item in story if isinstance(item, Table)
            and len(item._cellvalues[0]) == 7
            and item._cellvalues[0][0].getPlainText() == "Session date"
        )
        self.assertEqual(
            [cell.getPlainText() for cell in session_table._cellvalues[0]],
            ["Session date", "Session", "Status", "Count", "Result", "BP (mmHg)", "Pulse (bpm)"],
        )
        rows = [[cell.getPlainText() for cell in row] for row in session_table._cellvalues[1:]]
        self.assertEqual(rows[0][3:], ["1", "Single reading", "120/71", "61"])
        self.assertEqual(rows[1][3:], ["2", "Average", "126/77", "67"])
        self.assertEqual(rows[2][3:], ["0", "No readings", "-", "-"])
        output = Path(self.folder.name) / "session-results.pdf"
        build_report_pdf(data, output)
        self.assertTrue(output.read_bytes().startswith(b"%PDF-"))

    def test_deleted_reading_and_empty_session_are_excluded_from_report_until_restored(self):
        self.populate()
        delete_reading(self.database, reading_to_delete(self.database, "2026-01-01 00:00:00"))
        data = load_report_data(self.database, OPTIONS)
        self.assertEqual([r.systolic for r in data.readings], [121])
        self.assertEqual(data.sessions, ())
        delete_reading(self.database, reading_to_delete(self.database, "2025-12-31 23:59:59"))
        self.assertEqual(load_report_data(self.database, OPTIONS).sessions, ())
        deleted = next(row for row in list_deleted_readings(self.database) if row[1] == "2026-01-01 00:00:00")
        restore_reading(self.database, deleted[0])
        restored = load_report_data(self.database, OPTIONS)
        self.assertEqual([r.systolic for r in restored.readings], [120, 121])
        self.assertEqual([r.systolic for r in restored.sessions[0].readings], [120])

    def test_assessment_is_separate_and_requires_matching_report_snapshot(self):
        self.populate()
        readings = load_assessment_readings(self.database, OPTIONS.start, OPTIONS.end)
        assessment = build_assessment(OPTIONS.start, OPTIONS.end, readings, [r.timestamp for r in readings])
        options = replace(OPTIONS, assessment=assessment)
        data = load_report_data(self.database, options)
        self.assertEqual(assessment.average, (121, 72))
        with patch("bp_app.report_pdf.BaseDocTemplate.build") as build:
            build_report_pdf(data, Path(self.folder.name) / "unused.pdf")
        story = build.call_args.args[0]
        self.assertTrue(any(
            isinstance(item, Paragraph) and "Home-monitoring assessment" in item.getPlainText() for item in story
        ))
        assessment_table = next(
            item for item in story if isinstance(item, Table)
            and len(item._cellvalues[0]) == 4 and item._cellvalues[0][-1].getPlainText() == "Assessment"
        )
        self.assertEqual([row[-1].getPlainText() for row in assessment_table._cellvalues[1:]],
                         ["Excluded: day 1", "Included"])
        output = Path(self.folder.name) / "assessment.pdf"
        build_report_pdf(data, output)
        self.assertTrue(output.read_bytes().startswith(b"%PDF-"))
        with self.assertRaisesRegex(ValueError, "complete assessment period"):
            load_report_data(self.database, replace(options, start=date(2026, 1, 2)))
        archive_readings(self.database, [("2026-01-02 12:00:00", 125, 75, 65, 0, 0)])
        with self.assertRaisesRegex(ValueError, "changed since assessment review"):
            load_report_data(self.database, options)
        self.assertEqual(len(load_report_data(self.database, OPTIONS).readings), 3)

    def test_assessment_report_option_is_reviewed_and_invalidates_preview(self):
        self.populate()
        readings = load_assessment_readings(self.database, OPTIONS.start, OPTIONS.end)
        assessment = build_assessment(OPTIONS.start, OPTIONS.end, readings, [r.timestamp for r in readings])
        root = tk.Tk()
        root.withdraw()
        self.addCleanup(root.destroy)
        icons = (create_calendar_icon(root, "#315d8a"), create_calendar_icon(root, "#999999"))
        dialog = ReportDialog(root, self.database, parse_custom_date, center_window, icons, assessment=assessment)
        self.assertEqual(dialog.period.get(), "Custom")
        self.assertIs(dialog.selected_options().assessment, assessment)
        with patch("bp_app.report_view.open_report_file"):
            dialog.preview()
        self.assertIsNotNone(dialog.preview_bytes)
        dialog.include_assessment.set(False)
        self.assertIsNone(dialog.preview_bytes)
        self.assertIsNone(dialog.selected_options().assessment)
        self.assertTrue(dialog.close())

    def test_dashboard_assessment_to_report_uses_reviewed_data(self):
        self.populate()
        root = tk.Tk()
        root.withdraw()
        self.addCleanup(root.destroy)
        app = ReadingDisplay(root, Path(self.folder.name), Path(self.folder.name), self.database)
        app.dashboard.show_daily_averages.set(False)
        app.dashboard.show_target_lines.set(False)
        app.dashboard.assessment_button.invoke()
        assessment_dialog = app.assessment_dialog
        assessment_dialog.start.set("01/01/2026")
        assessment_dialog.end.set("02/01/2026")
        assessment_dialog.load_period()
        with patch("bp_app.home_assessment_view.messagebox.askyesno", return_value=True):
            assessment_dialog.confirm_all()
        assessment_dialog.calculate()
        self.assertEqual(assessment_dialog.report_button.cget("text"), "Preview assessment report")
        self.assertTrue(assessment_dialog.save_button.instate(["disabled"]))
        with patch("bp_app.report_view.open_report_file"):
            assessment_dialog.report_button.invoke()
        self.assertTrue(assessment_dialog.preview_bytes.startswith(b"%PDF-"))
        self.assertTrue(assessment_dialog.save_button.instate(["!disabled"]))
        expected = assessment_dialog.preview_bytes
        destination = Path(self.folder.name) / "assessment.pdf"
        with (
            patch("bp_app.report_view.messagebox.askyesno", return_value=True),
            patch("bp_app.report_view.filedialog.asksaveasfilename", return_value=str(destination)) as choose,
            patch("bp_app.report_view.messagebox.showinfo"),
        ):
            assessment_dialog.save_button.invoke()
        self.assertEqual(destination.read_bytes(), expected)
        self.assertEqual(choose.call_args.kwargs["initialfile"], "Home Monitoring Assessment.pdf")

        session = create_session(self.database, "2026-01-02", "morning")
        assign_readings(self.database, session, ("2026-01-02 23:59:59",))
        with patch("bp_app.report_view.messagebox.showerror") as error:
            assessment_dialog.report_button.invoke()
        error.assert_called_once()
        self.assertIn("changed since assessment review", error.call_args.args[1])
        self.assertIsNone(assessment_dialog.preview_bytes)
        self.assertTrue(assessment_dialog.save_button.instate(["disabled"]))
        previews = tuple(assessment_dialog.preview_files)
        self.assertTrue(assessment_dialog.close())
        self.assertTrue(all(not preview.exists() for preview in previews))

    def test_separate_assessment_report_contains_reviewed_data_and_optional_medication(self):
        self.populate()
        archive_readings(self.database, [("2026-01-02 12:00:00", 125, 75, 65, 0, 0)])
        readings = load_assessment_readings(self.database, OPTIONS.start, OPTIONS.end)
        assessment = build_assessment(OPTIONS.start, OPTIONS.end, readings, [r.timestamp for r in readings[:2]])
        options = replace(OPTIONS, assessment=assessment)
        data = load_report_data(self.database, options, require_targets=False, assessment_tracking=True)
        with patch("bp_app.assessment_report_pdf.BaseDocTemplate.build") as build:
            build_assessment_report_pdf(data, Path(self.folder.name) / "unused.pdf")
        story = build.call_args.args[0]
        headings = [item.getPlainText() for item in story if isinstance(item, Paragraph)]
        self.assertIn("Medication register", headings)
        self.assertIn("Patient-reported medication events", headings)
        charts = [item for item in story if isinstance(item, AssessmentChart)]
        self.assertEqual(len(charts), 2)
        self.assertEqual([chart.session_averages for chart in charts], [False, True])
        self.assertEqual([point.reading_count for point in charts[0].chart_data.pressure], [1, 1])
        self.assertEqual(charts[1].chart_data.pressure, ())
        self.assertIn("Dashed reference lines: systolic 140 mmHg; diastolic 90 mmHg.", " ".join(headings))
        self.assertIn("Dotted connectors show shifted pulse; rings mark overlaps.", " ".join(headings))
        chart = charts[0]
        chart.canv = MagicMock()
        with patch("bp_app.report_chart.PDFChartCanvas.create_line", autospec=True) as line:
            chart.draw()
        references = [call.kwargs for call in line.call_args_list if "target-line" in call.kwargs.get("tags", ())]
        self.assertEqual(len(references), 2)
        table = next(
            item for item in story if isinstance(item, Table)
            and len(item._cellvalues[0]) == 5 and item._cellvalues[0][0].getPlainText() == "Monitoring day"
        )
        self.assertEqual([row[-1].getPlainText() for row in table._cellvalues[1:]],
                         ["Excluded: day 1", "Included", "Not selected"])
        output = Path(self.folder.name) / "separate-assessment.pdf"
        build_assessment_report_pdf(data, output)
        self.assertTrue(output.read_bytes().startswith(b"%PDF-"))
        with patch("bp_app.assessment_report_pdf.BaseDocTemplate.build") as build:
            build_assessment_report_pdf(replace(data, targets=None, medications=(), events=()), output)
        headings = [item.getPlainText() for item in build.call_args.args[0] if isinstance(item, Paragraph)]
        self.assertNotIn("Medication register", headings)
        self.assertNotIn("Patient-reported medication events", headings)
        self.assertIn(
            "Reference lines are unavailable. Save your agreed values in Settings, then generate a new preview.",
            headings,
        )
        chart = next(item for item in build.call_args.args[0] if isinstance(item, AssessmentChart))
        self.assertIsNone(chart.data.targets)
        chart.canv = MagicMock()
        with patch("bp_app.report_chart.PDFChartCanvas.create_line", autospec=True) as line:
            chart.draw()
        self.assertFalse(any("target-line" in call.kwargs.get("tags", ()) for call in line.call_args_list))

    def test_both_report_charts_render_offset_pulse_connectors(self):
        self.populate()
        archive_readings(self.database, [
            ("2026-02-01 09:00:00", 120, 80, 60, 0, 0),
            ("2026-02-02 09:00:00", 140, 90, 40, 0, 0),
        ])
        options = replace(OPTIONS, start=date(2026, 2, 1), end=date(2026, 2, 2))
        readings = load_assessment_readings(self.database, options.start, options.end)
        assessment = build_assessment(options.start, options.end, readings, [r.timestamp for r in readings])
        report_data = load_report_data(self.database, options)
        assessment_data = load_report_data(
            self.database, replace(options, assessment=assessment),
            require_targets=False, assessment_tracking=True,
        )
        original_line = PDFChartCanvas.create_line

        for builder, data in (
            (build_report_pdf, report_data),
            (build_assessment_report_pdf, assessment_data),
        ):
            with self.subTest(builder=builder.__name__):
                connectors = []

                def capture_line(canvas, *coordinates, **kwargs):
                    if kwargs.get("tags") == "pulse-offset-connector":
                        connectors.append(kwargs)
                    return original_line(canvas, *coordinates, **kwargs)

                output = Path(self.folder.name) / f"{builder.__name__}.pdf"
                with patch.object(PDFChartCanvas, "create_line", capture_line):
                    builder(data, output)
                self.assertTrue(output.read_bytes().startswith(b"%PDF-"))
                self.assertTrue(connectors)
                self.assertTrue(all(connector.get("dash") for connector in connectors))
                if builder is build_assessment_report_pdf:
                    self.assertEqual(len(re.findall(rb"/Type\s*/Page\b", output.read_bytes())), 4)

    def test_assessment_report_includes_overnight_readings_without_extending_event_period(self):
        self.populate()
        save_settings(self.database, load_settings(self.database), AutomaticSessionSettings(True, "18:00", "10:00"))
        archive_readings(self.database, [
            ("2026-01-02 18:30:00", 120, 80, 70, 0, 0),
            ("2026-01-03 08:00:00", 121, 81, 70, 0, 0),
        ])
        readings = load_assessment_readings(self.database, OPTIONS.start, OPTIONS.end)
        assessment = build_assessment(OPTIONS.start, OPTIONS.end, readings, [r.timestamp for r in readings])
        options = replace(OPTIONS, assessment=assessment)
        data = load_report_data(self.database, options, require_targets=False, assessment_tracking=True)
        self.assertIn(datetime(2026, 1, 3, 8), {r.timestamp for r in data.readings})
        self.assertEqual([event.event.event_date for event in data.events], ["2026-01-02"])
        with patch("bp_app.assessment_report_pdf.BaseDocTemplate.build") as build:
            build_assessment_report_pdf(data, Path(self.folder.name) / "unused.pdf")
        charts = [item for item in build.call_args.args[0] if isinstance(item, AssessmentChart)]
        self.assertEqual(len(charts), 2)
        self.assertEqual(charts[0].chart_data.end, date(2026, 1, 2))
        point = next(point for point in charts[0].chart_data.pressure if point.timestamp.date() == date(2026, 1, 2))
        self.assertEqual(point.reading_count, 3)
        self.assertEqual(point.systolic, (121 + 120 + 121) / 3)

    def test_assessment_chart_averages_selected_readings_and_tracking_days(self):
        readings = (
            AssessmentReading(datetime(2026, 1, 1, 8), 120, 80, 60, 1, date(2026, 1, 1), "morning", "completed"),
            AssessmentReading(datetime(2026, 1, 1, 8, 2), 140, 90, 80, 1, date(2026, 1, 1), "morning", "completed"),
            AssessmentReading(datetime(2026, 1, 1, 12), 160, 100, 100, None, None, None, None),
            AssessmentReading(datetime(2026, 1, 1, 15), 100, 60, 50, 2, date(2026, 1, 2), "morning", "completed"),
            AssessmentReading(datetime(2026, 1, 1, 20), 180, 100, 80, 3, date(2026, 1, 1), "evening", "completed"),
            AssessmentReading(datetime(2026, 1, 1, 20, 2), 200, 110, 90, 3, date(2026, 1, 1), "evening", "completed"),
            AssessmentReading(datetime(2026, 1, 2, 8), 130, 80, 70, 4, date(2026, 1, 2), "morning", "completed"),
            AssessmentReading(datetime(2026, 1, 2, 8, 2), 130, 80, 70, 4, date(2026, 1, 2), "morning", "completed"),
            AssessmentReading(datetime(2026, 1, 2, 9), 160, 95, 70, 5, date(2026, 1, 2), "morning", "completed"),
            AssessmentReading(datetime(2026, 1, 4, 1), 125, 75, 65, 6, date(2026, 1, 3), "evening", "completed", True),
        )
        selected = [reading.timestamp for index, reading in enumerate(readings) if index != 5]
        assessment = build_assessment(date(2026, 1, 1), date(2026, 1, 3), readings, selected)
        daily = assessment_chart_data(assessment, assessment.start, assessment.end)
        sessions = assessment_chart_data(assessment, assessment.start, assessment.end, session_averages=True)
        self.assertEqual(
            [(p.timestamp, p.systolic, p.diastolic, p.reading_count) for p in daily.pressure],
            [(datetime(2026, 1, 1, 12), 140, 86, 5), (datetime(2026, 1, 2, 12), 140, 85, 3),
             (datetime(2026, 1, 3, 12), 125, 75, 1)],
        )
        self.assertEqual([point.bpm for point in daily.pulse], [74, 70, 65])
        self.assertEqual(
            [(p.timestamp, p.systolic, p.diastolic, p.reading_count) for p in sessions.pressure],
            [(datetime(2026, 1, 1, 6), 130, 85, 2), (datetime(2026, 1, 1, 18), 180, 100, 1),
             (datetime(2026, 1, 2, 6), 140, 85, 3), (datetime(2026, 1, 3, 18), 125, 75, 1)],
        )
        self.assertEqual(assessment.average, (136, 83))

    def test_assessment_session_chart_shows_each_slot_and_breaks_missing_gaps(self):
        self.populate()
        data = load_report_data(self.database, OPTIONS)
        readings = (
            AssessmentReading(datetime(2026, 1, 1, 8), 120, 80, 60, 1, date(2026, 1, 1), "morning", "completed"),
            AssessmentReading(datetime(2026, 1, 1, 20), 130, 85, 65, 2, date(2026, 1, 1), "evening", "completed"),
            AssessmentReading(datetime(2026, 1, 2, 8), 140, 90, 70, 3, date(2026, 1, 2), "morning", "completed"),
            AssessmentReading(datetime(2026, 1, 3, 20), 135, 85, 75, 4, date(2026, 1, 3), "evening", "completed"),
        )
        assessment = build_assessment(date(2026, 1, 1), date(2026, 1, 3), readings,
                                      [reading.timestamp for reading in readings])
        chart = AssessmentChart(
            data, assessment_chart_data(assessment, assessment.start, assessment.end, session_averages=True),
            session_averages=True,
        )
        register_report_fonts()
        chart.canv = MagicMock()
        labels, lines = [], []
        original_text, original_line = PDFChartCanvas.create_text, PDFChartCanvas.create_line

        def capture_text(canvas, x, y, **kwargs):
            if kwargs.get("tags") == "x-axis-tick":
                labels.append(kwargs["text"])
            return original_text(canvas, x, y, **kwargs)

        def capture_line(canvas, *coordinates, **kwargs):
            if kwargs.get("tags") == "pulse-line":
                lines.append(coordinates)
            return original_line(canvas, *coordinates, **kwargs)

        with patch.object(PDFChartCanvas, "create_text", capture_text), \
             patch.object(PDFChartCanvas, "create_line", capture_line):
            chart.draw()
        self.assertEqual(labels, ["AM", "PM", "01/01", "AM", "PM", "02/01", "AM", "PM", "03/01"])
        self.assertEqual(len(lines), 1)
        self.assertEqual(len(lines[0]), 6)

    def test_assessment_charts_paginate_long_period_without_losing_dates(self):
        self.populate()
        options = replace(OPTIONS, end=date(2026, 1, 8))
        readings = load_assessment_readings(self.database, options.start, options.end)
        assessment = build_assessment(options.start, options.end, readings, [r.timestamp for r in readings])
        data = load_report_data(self.database, replace(options, assessment=assessment),
                                require_targets=False, assessment_tracking=True)
        output = Path(self.folder.name) / "assessment-eight-days.pdf"
        charts = []
        original_draw = AssessmentChart.draw

        def capture_chart(chart):
            charts.append((chart.canv.getPageNumber(), chart.session_averages,
                           chart.chart_data.start, chart.chart_data.end))
            original_draw(chart)

        with patch.object(AssessmentChart, "draw", capture_chart):
            build_assessment_report_pdf(data, output)
        self.assertEqual([(session, start, end) for _, session, start, end in charts], [
            (False, date(2026, 1, 1), date(2026, 1, 7)),
            (False, date(2026, 1, 8), date(2026, 1, 8)),
            (True, date(2026, 1, 1), date(2026, 1, 7)),
            (True, date(2026, 1, 8), date(2026, 1, 8)),
        ])
        dimensions = [
            (float(width), float(height))
            for width, height in re.findall(rb"/MediaBox\s*\[\s*0\s+0\s+([\d.]+)\s+([\d.]+)\s*\]", output.read_bytes())
        ]
        self.assertEqual([page for page, *_ in charts], list(range(charts[0][0], charts[0][0] + 4)))
        self.assertTrue(all(dimensions[page - 1][0] > dimensions[page - 1][1] for page, *_ in charts))
        self.assertLess(dimensions[0][0], dimensions[0][1])
        self.assertLess(dimensions[-1][0], dimensions[-1][1])

    def test_patient_and_gp_details_are_read_from_one_snapshot(self):
        self.populate()
        with closing(connect_database(self.database)) as connection:
            connection.execute("PRAGMA journal_mode = WAL")

        class InterleavedConnection:
            def __init__(inner_self, connection):
                inner_self.connection = connection

            def execute(inner_self, sql, *args):
                result = inner_self.connection.execute(sql, *args)
                if "FROM personal_details" in sql:
                    with closing(connect_database(self.database)) as writer:
                        with writer:
                            writer.execute("UPDATE gp_details SET practitioner_name = ?, revision = ?",
                                           ("New GP", "c" * 32))
                return result

            def close(inner_self):
                inner_self.connection.close()

        with patch("bp_app.report_data.connect_database",
                   side_effect=lambda *args, **kwargs: InterleavedConnection(connect_database(*args, **kwargs))):
            data = load_report_data(self.database, OPTIONS)
        self.assertEqual(data.gp.practitioner_name, "Dr Example")
        with closing(connect_database(self.database)) as connection:
            self.assertEqual(connection.execute("SELECT practitioner_name FROM gp_details").fetchone()[0], "New GP")

    def test_history_icons_notes_and_unrecognized_flags(self):
        self.populate()
        data = load_report_data(self.database, OPTIONS)
        reading = data.readings[0]
        readings = tuple(
            replace(reading, movement=movement, heartbeat=heartbeat, note=f"Note {index}")
            for index, (movement, heartbeat) in enumerate(((0, 0), (1, 0), (0, 1), (1, 1), (2, -1)))
        )

        def history_table(report):
            with patch("bp_app.report_pdf.BaseDocTemplate.build") as build:
                build_report_pdf(report, Path(self.folder.name) / "unused.pdf")
            return next(
                item for item in build.call_args.args[0]
                if isinstance(item, Table)
                and len(item._cellvalues[0]) == 6
                and item._cellvalues[0][4].getPlainText() == "Observations"
            )

        history = history_table(replace(data, readings=readings))
        headers = [cell.getPlainText() for cell in history._cellvalues[0]]
        self.assertEqual(headers[-2:], ["Observations", "Measurement notes"])
        rows = history._cellvalues[1:]
        self.assertEqual(rows[0][4].getPlainText(), "")
        self.assertEqual([row[5].getPlainText() for row in rows], [f"Note {i}" for i in range(5)])
        for row, expected in zip(rows[1:4], (("arm.png", None), (None, "heart.png"), ("arm.png", "heart.png"))):
            icons = row[4][0]._cellvalues[0]
            self.assertEqual(
                tuple(Path(icon.filename).name if isinstance(icon, Image) else None for icon in icons),
                expected,
            )
        self.assertIn("Unrecognized movement flag: 2", rows[4][4][0].getPlainText())
        self.assertIn("Unrecognized heartbeat flag: -1", rows[4][4][1].getPlainText())
        excluded = history_table(replace(data, readings=readings, options=replace(OPTIONS, include_notes=False)))
        self.assertTrue(all(not row[5].getPlainText() for row in excluded._cellvalues[1:]))

        with patch("bp_app.report_pdf.BaseDocTemplate.build") as build:
            build_report_pdf(
                replace(data, readings=readings, options=replace(OPTIONS, include_observations=False)),
                Path(self.folder.name) / "unused.pdf",
            )
        story = build.call_args.args[0]
        history = next(
            item for item in story
            if isinstance(item, Table)
            and len(item._cellvalues[0]) == 5
            and item._cellvalues[0][-1].getPlainText() == "Measurement notes"
        )
        self.assertEqual(
            [cell.getPlainText() for cell in history._cellvalues[0]],
            ["Date and time", "Systolic", "Diastolic", "Pulse", "Measurement notes"],
        )
        self.assertEqual(
            [row[-1].getPlainText() for row in history._cellvalues[1:]],
            [f"Note {i}" for i in range(5)],
        )
        self.assertFalse(any(
            isinstance(item, Table) and len(item._cellvalues[0]) == 4
            and isinstance(item._cellvalues[0][0], Image)
            and item._cellvalues[0][1].getPlainText() == "Movement detected"
            for item in story
        ))
        output = Path(self.folder.name) / "without-observations.pdf"
        build_report_pdf(replace(data, options=replace(OPTIONS, include_observations=False)), output)
        self.assertTrue(output.read_bytes().startswith(b"%PDF-"))

        long_note = replace(reading, movement=1, heartbeat=1, note="Long measurement note. " * 1200)
        output = Path(self.folder.name) / "long-note.pdf"
        build_report_pdf(replace(data, readings=(long_note,)), output)
        self.assertTrue(output.read_bytes().startswith(b"%PDF-"))

    def test_manual_provenance_in_history_with_and_without_observations(self):
        self.populate()
        save_manual_measurements(self.database, [ManualMeasurement(datetime(2026, 1, 1, 10), 125, 82, 67)])
        data = load_report_data(self.database, OPTIONS)
        self.assertEqual([reading.manual for reading in data.readings], [False, True, False])
        for include in (True, False):
            with self.subTest(include_observations=include):
                options = replace(OPTIONS, include_observations=include)
                with patch("bp_app.report_pdf.BaseDocTemplate.build") as build:
                    build_report_pdf(replace(data, options=options), Path(self.folder.name) / "unused.pdf")
                history = next(
                    item for item in build.call_args.args[0]
                    if isinstance(item, Table)
                    and len(item._cellvalues[0]) == (6 if include else 5)
                    and item._cellvalues[0][-1].getPlainText() == "Measurement notes"
                )
                manual = history._cellvalues[2]
                self.assertIn("Manual entry", manual[0].getPlainText())
                if include:
                    self.assertEqual(manual[4].getPlainText(), "Not recorded (manual entry)")
                output = Path(self.folder.name) / f"manual-{include}.pdf"
                build_report_pdf(replace(data, options=options), output)
                self.assertTrue(output.read_bytes().startswith(b"%PDF-"))

    def test_csv_import_provenance_and_missing_observations_in_report(self):
        self.populate()
        save_import(self.database, [
            ImportRow(2, ImportReading(ManualMeasurement(datetime(2026, 1, 1, 10), 125, 82, 67),
                                      None, 1, "Imported note")),
        ])
        data = load_report_data(self.database, OPTIONS)
        reading = data.readings[1]
        self.assertTrue(reading.imported)
        self.assertFalse(reading.manual)
        self.assertFalse(reading.movement_recorded)
        self.assertTrue(reading.heartbeat_recorded)
        self.assertEqual(reading.note, "Imported note")
        with patch("bp_app.report_pdf.BaseDocTemplate.build") as build:
            build_report_pdf(data, Path(self.folder.name) / "unused.pdf")
        history = next(
            item for item in build.call_args.args[0]
            if isinstance(item, Table) and len(item._cellvalues[0]) == 6
            and item._cellvalues[0][-1].getPlainText() == "Measurement notes"
        )
        row = history._cellvalues[2]
        self.assertIn("CSV import", row[0].getPlainText())
        self.assertTrue(any(isinstance(item, Paragraph) and "Movement not recorded" in item.getPlainText()
                            for item in row[4]))
        output = Path(self.folder.name) / "import.pdf"
        build_report_pdf(data, output)
        self.assertTrue(output.read_bytes().startswith(b"%PDF-"))

    def test_report_chart_uses_full_selected_period_and_readable_axes(self):
        self.populate()
        data = load_report_data(self.database, OPTIONS)
        register_report_fonts()
        readings = (
            replace(data.readings[0], timestamp=datetime(2026, 1, 1, 3), systolic=110, diastolic=70, pulse=60),
            replace(data.readings[1], timestamp=datetime(2026, 1, 1, 21), systolic=130, diastolic=80, pulse=80),
        )
        options = replace(OPTIONS, end=date(2026, 1, 1), chart_period="24 Hrs",
                          palette="Protanopia", daily_averages=False)
        daily = replace(data, readings=readings, options=options)
        chart = ReadingChart(daily)
        chart.canv = MagicMock()
        chart.draw()
        labels = [call.args[2] for call in chart.canv.drawString.call_args_list]
        self.assertIn("Blood pressure and pulse", labels)
        self.assertIn("Systolic", labels)
        self.assertIn("Diastolic", labels)
        self.assertIn("Pulse", labels)
        self.assertIn("Systolic reference", labels)
        self.assertIn("Diastolic reference", labels)
        self.assertIn("mmHg", labels)
        self.assertIn("bpm", labels)
        self.assertIn(colors.HexColor("#D55E00"), [c.args[0] for c in chart.canv.setStrokeColor.call_args_list])
        self.assertTrue(chart.canv.setDash.called)
        empty_chart = ReadingChart(replace(daily, readings=()))
        empty_chart.canv = MagicMock()
        empty_chart.draw()
        empty_labels = [call.args[2] for call in empty_chart.canv.drawString.call_args_list]
        self.assertIn("No readings in this range", empty_labels)
        self.assertIn("Systolic reference", empty_labels)
        self.assertIn("Diastolic reference", empty_labels)
        hidden_chart = ReadingChart(replace(daily, options=replace(options, show_ranges=False)))
        hidden_chart.canv = MagicMock()
        hidden_chart.draw()
        hidden_labels = [call.args[2] for call in hidden_chart.canv.drawString.call_args_list]
        self.assertNotIn("Systolic reference", hidden_labels)
        self.assertNotIn("Diastolic reference", hidden_labels)

        monthly = replace(daily, options=replace(options, end=date(2026, 1, 30), chart_period="30 Days"))
        points = report_chart_data(monthly)
        self.assertEqual((len(points.pressure), points.pressure[0].systolic, points.pulse[0].bpm), (1, 120, 70))
        chart = ReadingChart(monthly)
        chart.canv = MagicMock()
        chart.draw()
        labels = [call.args[2] for call in chart.canv.drawString.call_args_list]
        self.assertIn("Blood pressure and pulse", labels)
        with patch("bp_app.report_pdf.BaseDocTemplate.build") as build:
            build_report_pdf(monthly, Path(self.folder.name) / "unused.pdf")
        self.assertEqual(sum(
            isinstance(item, Paragraph) and "Calendar-day means" in item.getPlainText()
            for item in build.call_args.args[0]
        ), 1)
        custom = report_chart_data(replace(monthly, options=replace(monthly.options, chart_period="Custom")))
        self.assertFalse(custom.daily_averages)
        self.assertEqual(len(custom.raw), 2)

        evening = report_chart_data(replace(data, options=replace(OPTIONS, chart_display="Evening Sessions")))
        self.assertEqual([point.systolic for point in evening.raw], [120])

    def test_daily_average_charts_group_filtered_readings_by_calendar_date(self):
        self.populate()
        data = load_report_data(self.database, OPTIONS)
        session_id = data.sessions[0].session_id
        readings = (
            replace(data.readings[0], timestamp=datetime(2026, 1, 1, 8),
                    systolic=100, diastolic=60, pulse=60, session_id=session_id),
            replace(data.readings[0], timestamp=datetime(2026, 1, 1, 20),
                    systolic=140, diastolic=80, pulse=80, session_id=session_id),
            replace(data.readings[1], timestamp=datetime(2026, 1, 2, 8),
                    systolic=160, diastolic=100, pulse=100, session_id=None),
        )
        options = replace(OPTIONS, end=date(2026, 3, 1), chart_period="Custom", line_style="Smoothed Trend Line")
        daily = report_chart_data(replace(data, readings=readings, options=options), daily_averages=True)
        self.assertTrue(daily.daily_averages)
        self.assertEqual([(point.timestamp, point.systolic, point.diastolic, point.reading_count)
                          for point in daily.pressure], [
            (datetime(2026, 1, 1, 12), 120, 70, 2),
            (datetime(2026, 1, 2, 12), 160, 100, 1),
        ])
        self.assertEqual([point.bpm for point in daily.pulse], [70, 100])
        one_day = report_chart_data(
            replace(data, readings=readings, options=replace(options, end=date(2026, 1, 1), chart_period="24 Hrs")),
            daily_averages=True,
        )
        self.assertEqual([(point.systolic, point.reading_count) for point in one_day.pressure], [(120, 2)])
        filtered = report_chart_data(
            replace(data, readings=readings, options=replace(options, chart_display="Evening Sessions")),
            daily_averages=True,
        )
        self.assertEqual([(point.systolic, point.reading_count) for point in filtered.pressure], [(120, 2)])
        self.assertEqual(report_chart_data(replace(data, readings=(), options=options),
                                           daily_averages=True).pressure, ())
        chart = ReadingChart(replace(data, readings=readings, options=replace(options, daily_averages=True)))
        chart.canv = MagicMock()
        with patch("bp_app.report_chart.draw_dashboard_chart") as draw:
            chart.draw()
        self.assertTrue(draw.call_args.args[3].daily_averages)
        self.assertEqual(draw.call_args.args[7], data.targets)
        self.assertEqual(draw.call_args.args[4], DASHBOARD_NORMAL_PALETTE)
        filtered_data = replace(data, readings=readings, options=replace(
            options, daily_averages=False, show_ranges=False, chart_display="Evening Sessions",
        ))
        chart = ReadingChart(filtered_data)
        chart.canv = MagicMock()
        with patch("bp_app.report_chart.draw_dashboard_chart") as draw:
            chart.draw()
        self.assertFalse(draw.call_args.args[3].daily_averages)
        self.assertEqual(len(draw.call_args.args[3].raw), 2)
        self.assertIsNone(draw.call_args.args[7])

    def test_daily_average_chart_labels_calendar_dates_not_measurement_times(self):
        self.populate()
        data = load_report_data(self.database, OPTIONS)
        register_report_fonts()
        for days, period in ((1, "24 Hrs"), (7, "7 Days")):
            with self.subTest(days=days):
                options = replace(OPTIONS, end=date(2026, 1, days), chart_period=period)
                chart = ReadingChart(replace(data, options=replace(options, daily_averages=True)))
                chart.canv = MagicMock()
                chart.draw()
                labels = [call.args[2] for call in chart.canv.drawString.call_args_list]
                self.assertIn("Thu 1 Jan", labels)
                self.assertIn("n=1", labels)
                self.assertNotIn("00:00", labels)

    def test_daily_average_pages_explain_their_basis(self):
        self.populate()
        data = load_report_data(self.database, OPTIONS)
        with patch("bp_app.report_pdf.BaseDocTemplate.build") as build:
            build_report_pdf(data, Path(self.folder.name) / "unused.pdf")
        paragraphs = [item.getPlainText() for item in build.call_args.args[0] if isinstance(item, Paragraph)]
        self.assertIn("Blood pressure and pulse", paragraphs)
        descriptions = [text for text in paragraphs if text.startswith("Calendar-day means")]
        self.assertEqual(len(descriptions), 1)
        self.assertTrue(all("Day 1 is included" in text and "not session or assessment averages" in text
                            for text in descriptions))

    def test_pdf_dashboard_chart_renders_both_axes_and_reference_lines(self):
        self.populate()
        data = load_report_data(self.database, OPTIONS)
        register_report_fonts()
        chart = ReadingChart(data)
        chart.canv = MagicMock()
        labels, rectangles, lines = [], [], []
        original_text = PDFChartCanvas.create_text
        original_rectangle = PDFChartCanvas.create_rectangle
        original_line = PDFChartCanvas.create_line

        def capture_text(canvas, x, y, **options):
            labels.append(options.get("tags", ()))
            return original_text(canvas, x, y, **options)

        def capture_rectangle(canvas, x1, y1, x2, y2, **options):
            rectangles.append((x1, x2, options.get("tags", ())))
            return original_rectangle(canvas, x1, y1, x2, y2, **options)

        def capture_line(canvas, *coordinates, **options):
            lines.append((coordinates, options))
            return original_line(canvas, *coordinates, **options)

        with patch.object(PDFChartCanvas, "create_text", capture_text), \
             patch.object(PDFChartCanvas, "create_rectangle", capture_rectangle), \
             patch.object(PDFChartCanvas, "create_line", capture_line):
            chart.draw()
        self.assertTrue(any("pressure-y-axis-tick" in tags for tags in labels))
        self.assertTrue(any("pulse-y-axis-tick" in tags for tags in labels))
        self.assertFalse(any("target-band" in tags for _, _, tags in rectangles))
        references = [options for _, options in lines if "target-line" in options.get("tags", ())]
        self.assertEqual(len(references), 2)
        self.assertNotEqual(references[0]["fill"], references[1]["fill"])
        self.assertNotEqual(references[0]["dash"], references[1]["dash"])
        axis = next((x1, x2) for x1, x2, tags in rectangles if tags == "chart-axis")
        self.assertGreater(axis[1] - axis[0], 500)

    def test_weekly_dashboard_chart_and_accessibility_render_in_pdf(self):
        self.populate()
        data = load_report_data(self.database, OPTIONS)
        readings = (
            replace(data.readings[0], timestamp=datetime(2026, 1, 1, 8)),
            replace(data.readings[0], timestamp=datetime(2026, 1, 2, 8), systolic=130),
            replace(data.readings[1], timestamp=datetime(2026, 1, 3, 8), systolic=140),
        )
        options = replace(
            OPTIONS, end=date(2026, 1, 7), chart_period="7 Days",
            line_style="Hybrid (Raw Dots + Smooth Line)", palette="Dyslexia",
        )
        data = replace(data, readings=readings, options=options)
        register_report_fonts()
        chart = ReadingChart(data)
        chart.canv = MagicMock()
        chart.draw()
        labels = [call.args[2] for call in chart.canv.drawString.call_args_list]
        self.assertIn("Thu 1 Jan", labels)
        self.assertIn("n=1", labels)
        self.assertIn(colors.HexColor("#FAF8F5"), [c.args[0] for c in chart.canv.setFillColor.call_args_list])
        self.assertTrue(chart.canv.setDash.called)
        output = Path(self.folder.name) / "weekly.pdf"
        build_report_pdf(data, output)
        self.assertTrue(output.read_bytes().startswith(b"%PDF-"))

    def test_one_year_limit_and_required_ranges(self):
        self.assertEqual(earliest_report_date(date(2024, 2, 29)), date(2023, 3, 1))
        self.assertEqual(earliest_report_date(date(2025, 2, 28)), date(2024, 2, 29))
        save_personal_details(self.database, PersonalDetailsSnapshot(None, None), PATIENT)
        with self.assertRaisesRegex(ValueError, "values in Settings"):
            load_report_data(self.database, OPTIONS)
        with self.assertRaisesRegex(ValueError, "one year"):
            load_report_data(self.database, replace(OPTIONS, start=date(2025, 1, 1)))
        with self.assertRaisesRegex(ValueError, "valid reporting period"):
            load_report_data(self.database, replace(OPTIONS, start=None))
        save_targets(self.database, load_targets(self.database), Targets(140, 90))
        data = load_report_data(self.database, replace(OPTIONS, start=date(2025, 1, 3)))
        with self.assertRaisesRegex(ValueError, "values in Settings"):
            build_report_pdf(replace(data, targets=None), Path(self.folder.name) / "missing.pdf")

    def test_real_pdf_has_one_landscape_chart_page_between_portrait_pages(self):
        self.populate()
        data = load_report_data(self.database, OPTIONS)
        output = Path(self.folder.name) / "orientations.pdf"
        chart_pages = []
        original_draw = ReadingChart.draw

        def capture_chart(chart):
            chart_pages.append(chart.canv.getPageNumber())
            original_draw(chart)

        with patch.object(ReadingChart, "draw", capture_chart):
            build_report_pdf(data, output)
        dimensions = [
            (float(width), float(height))
            for width, height in re.findall(rb"/MediaBox\s*\[\s*0\s+0\s+([\d.]+)\s+([\d.]+)\s*\]", output.read_bytes())
        ]
        self.assertEqual([width > height for width, height in dimensions], [False, True, False])
        self.assertEqual(chart_pages, [2])
        monthly = replace(data, options=replace(OPTIONS, end=date(2026, 1, 30), chart_period="30 Days"))
        build_report_pdf(monthly, output)
        dimensions = re.findall(rb"/MediaBox\s*\[\s*0\s+0\s+([\d.]+)\s+([\d.]+)\s*\]", output.read_bytes())
        self.assertEqual([float(width) > float(height) for width, height in dimensions],
                         [False, True, False])

    def test_optional_statistics_uses_latest_unfiltered_readings_and_real_pdf(self):
        self.populate()
        data = load_report_data(self.database, OPTIONS)
        readings = tuple(
            replace(data.readings[0], timestamp=datetime(2026, 1, 1, hour),
                    systolic=systolic, diastolic=diastolic, session_id=None)
            for hour, systolic, diastolic in (
                (1, 110, 70), (2, 130, 80), (3, 80, 85), (4, 142, 50), (5, 150, 95),
            )
        )
        options = replace(OPTIONS, include_statistics=True, chart_display="Evening Sessions")
        selected = replace(data, readings=readings, options=options)
        output = Path(self.folder.name) / "statistics.pdf"
        with patch("bp_app.report_pdf.BaseDocTemplate.build") as build:
            build_report_pdf(selected, output)
        story = build.call_args.args[0]
        snapshot = next(item for item in story if isinstance(item, StatisticsSnapshot))
        self.assertEqual([reading[0].hour for reading in snapshot.readings], [2, 3, 4, 5])
        paragraphs = [item.getPlainText() for item in story if isinstance(item, Paragraph)]
        self.assertTrue(any("not a diagnosis" in text for text in paragraphs))
        self.assertTrue(any("135/85" in text and "yellow" in text for text in paragraphs))
        self.assertTrue(any("outside purple" in text for text in paragraphs))
        tables = [item for item in story if isinstance(item, Table)]
        range_values = [
            cell.getPlainText() for item in tables for row in item._cellvalues
            for cell in row if isinstance(cell, Paragraph)
        ]
        self.assertIn("Check", range_values)
        self.assertIn("Low+high", range_values)
        self.assertIn("Home high", range_values)

        captured = []
        original = PDFStatisticsCanvas.create_oval

        def capture(canvas, *coordinates, **kwargs):
            captured.append(kwargs.get("tags", ()))
            return original(canvas, *coordinates, **kwargs)

        with patch.object(PDFStatisticsCanvas, "create_oval", capture):
            build_report_pdf(selected, output)
        self.assertTrue(output.read_bytes().startswith(b"%PDF-"))
        self.assertEqual(sum("point" in tags for tags in captured), 4)
        self.assertEqual(sum("latest" in tags for tags in captured), 1)

        with patch("bp_app.report_pdf.BaseDocTemplate.build") as build:
            build_report_pdf(replace(selected, options=replace(options, include_statistics=False)), output)
        self.assertFalse(any(isinstance(item, StatisticsSnapshot) for item in build.call_args.args[0]))
        build_report_pdf(replace(selected, readings=()), output)
        self.assertTrue(output.read_bytes().startswith(b"%PDF-"))

    def test_pdf_statistics_chart_omits_labels_overlapping_readings(self):
        register_report_fonts()
        snapshot = StatisticsSnapshot(((datetime(2026, 1, 1), 165, 70, 60),))
        snapshot.canv = MagicMock()
        snapshot.draw()
        labels = [call.args[2] for call in snapshot.canv.drawString.call_args_list]
        self.assertNotIn("High", labels)
        self.assertIn("1", labels)
        fills = [call.args[0] for call in snapshot.canv.setFillColor.call_args_list]
        self.assertIn(colors.HexColor("#ef9da8"), fills)
        self.assertIn(colors.HexColor("#8fd2a1"), fills)

    def test_dialog_period_presets_and_one_year_limit(self):
        root = tk.Tk()
        root.withdraw()
        self.addCleanup(root.destroy)
        icons = (create_calendar_icon(root, "#315d8a"), create_calendar_icon(root, "#999999"))
        dialog = ReportDialog(root, self.database, parse_custom_date, center_window, icons, "Tritanopia")
        self.assertEqual(tuple(dialog.period_box["values"]),
                         ("24 Hrs (today)", "Last 7 days", "Last 30 days", "Custom"))
        for label, days, chart_period in (
            ("24 Hrs (today)", 1, "24 Hrs"), ("Last 7 days", 7, "7 Days"),
            ("Last 30 days", 30, "30 Days"),
        ):
            dialog.period.set(label)
            options = dialog.selected_options()
            self.assertEqual((options.end - options.start).days + 1, days)
            self.assertEqual((options.chart_period, options.palette), (chart_period, "Tritanopia"))
        dialog.period.set("Last 12 months")
        with self.assertRaisesRegex(ValueError, "valid reporting period"):
            dialog.selected_options()
        dialog.period.set("Custom")
        dialog.start.set("01/01/2024")
        dialog.end.set("31/12/2024")
        self.assertEqual(dialog.selected_options().start, date(2024, 1, 1))
        dialog.start.set("01/01/2024")
        dialog.end.set("01/01/2025")
        with self.assertRaisesRegex(ValueError, "one year"):
            dialog.selected_options()
        self.assertTrue(dialog.close())

    def test_real_pdf_escapes_text_rejects_unsupported_glyphs_and_handles_empty_data(self):
        self.populate()
        data = load_report_data(self.database, OPTIONS)
        output = Path(self.folder.name) / "report.pdf"
        build_report_pdf(replace(data, patient=replace(data.patient, name="Test <&> Patient")), output)
        self.assertTrue(output.read_bytes().startswith(b"%PDF-"))
        with self.assertRaisesRegex(ValueError, "cannot display"):
            build_report_pdf(replace(data, patient=replace(data.patient, name="Test \U0001f600")), output)
        with self.assertRaisesRegex(ValueError, "cannot display"):
            build_report_pdf(replace(data, patient=replace(data.patient, name="\u0645\u062d\u0645\u062f")), output)
        with self.assertRaisesRegex(ValueError, "first page"):
            build_report_pdf(replace(data, gp=replace(data.gp, practice_name="Example " * 4000)), output)
        long_event = replace(data.events[0].event, notes="Long patient note. " * 1200)
        build_report_pdf(replace(data, events=(ReportEvent(long_event, "Example drug"),)), output)
        self.assertTrue(output.read_bytes().startswith(b"%PDF-"))
        empty = load_report_data(self.database, replace(OPTIONS, start=date(2030, 1, 1), end=date(2030, 1, 2)))
        build_report_pdf(empty, output)
        self.assertTrue(output.read_bytes().startswith(b"%PDF-"))
        self.assertEqual(rounded_average([120, 121]), 121)

    def test_body_text_and_observation_icons_are_balanced(self):
        self.populate()
        data = load_report_data(self.database, OPTIONS)
        with patch("bp_app.report_pdf.BaseDocTemplate.build") as build, \
             patch("bp_app.report_pdf.BaseDocTemplate.addPageTemplates") as templates:
            build_report_pdf(data, Path(self.folder.name) / "unused.pdf")
        story = build.call_args.args[0]

        def contents(item):
            yield item
            if isinstance(item, Table):
                for row in item._cellvalues:
                    for cell in row:
                        yield from contents(cell)
            elif isinstance(item, (list, tuple)):
                for part in item:
                    yield from contents(part)

        elements = tuple(contents(story))
        body = [
            item for item in elements
            if isinstance(item, Paragraph) and item.style.name in ("report", "subtitle")
        ]
        font_sizes = {item.style.fontSize for item in body}
        self.assertEqual(len(font_sizes), 1)
        font_size = font_sizes.pop()
        self.assertGreaterEqual(font_size, 9)
        icons = [
            item for item in elements
            if isinstance(item, Image) and Path(item.filename).name in ("arm.png", "heart.png")
        ]
        self.assertTrue(icons)
        self.assertTrue(all(1.5 * font_size <= icon.drawWidth <= 2.5 * font_size for icon in icons))
        chart = ReadingChart(data)
        chart.canv = MagicMock()
        chart.draw()
        self.assertEqual(chart.canv.setFont.call_args.args[1], font_size)
        footer_canvas = MagicMock()
        page_template = templates.call_args.args[0][0]
        page_template.onPage(footer_canvas, SimpleNamespace(page=1, pageTemplate=page_template))
        self.assertEqual(footer_canvas.setFont.call_args.args[1], font_size)

    def test_preview_invalidation_reviewed_save_and_cleanup(self):
        self.populate()
        root = tk.Tk()
        root.withdraw()
        self.addCleanup(root.destroy)
        icons = (create_calendar_icon(root, "#315d8a"), create_calendar_icon(root, "#999999"))
        dialog = ReportDialog(root, self.database, parse_custom_date, center_window, icons)
        for button in dialog.date_controls[1::2]:
            self.assertEqual(str(button.cget("compound")), "image")
            self.assertEqual(len(button.cget("image")), 3)
            self.assertTrue(button.instate(["disabled"]))
        dialog.period.set("Custom")
        for button in dialog.date_controls[1::2]:
            self.assertTrue(button.instate(["!disabled"]))
        dialog.start.set("01/02/2024")
        dialog.date_controls[1].invoke()
        picker = next(child for child in dialog.winfo_children() if isinstance(child, tk.Toplevel))
        widgets = [picker]
        for widget in widgets:
            widgets.extend(widget.winfo_children())
        next(widget for widget in widgets if widget.winfo_class() == "TButton" and widget.cget("text") == "29").invoke()
        self.assertEqual(dialog.start.get(), "29/02/2024")
        self.assertIs(root.grab_current(), dialog)
        dialog.start.set("01/01/2026")
        dialog.end.set("02/01/2026")
        with patch("bp_app.report_view.open_report_file"):
            dialog.preview()
        self.assertFalse(dialog.selected_options().include_statistics)
        dialog.include_statistics.set(True)
        self.assertIsNone(dialog.preview_bytes)
        self.assertEqual(str(dialog.save_button["state"]), "disabled")
        self.assertTrue(dialog.selected_options().include_statistics)
        with patch("bp_app.report_view.open_report_file"):
            dialog.preview()
        self.assertEqual(str(dialog.save_button["state"]), "normal")
        self.assertTrue(dialog.selected_options().include_observations)
        widgets = [dialog]
        for widget in widgets:
            widgets.extend(widget.winfo_children())
        checkbox = next(
            widget for widget in widgets
            if widget.winfo_class() == "TCheckbutton" and widget.cget("text") == "Include observations"
        )
        checkbox.invoke()
        self.assertIsNone(dialog.preview_bytes)
        self.assertEqual(str(dialog.save_button["state"]), "disabled")
        self.assertFalse(dialog.selected_options().include_observations)
        with patch("bp_app.report_view.open_report_file"):
            dialog.preview()
        self.assertEqual(str(dialog.save_button["state"]), "normal")
        checkbox.invoke()
        self.assertTrue(dialog.selected_options().include_observations)
        self.assertIsNone(dialog.preview_bytes)
        self.assertEqual(str(dialog.save_button["state"]), "disabled")
        with patch("bp_app.report_view.open_report_file"):
            dialog.preview()
        dialog.include_notes.set(False)
        self.assertIsNone(dialog.preview_bytes)
        self.assertEqual(str(dialog.save_button["state"]), "disabled")
        with patch("bp_app.report_view.open_report_file"):
            dialog.preview()
        expected = dialog.preview_bytes
        destination = Path(self.folder.name) / "saved.pdf"
        with patch("bp_app.report_view.messagebox.askyesno", return_value=True), \
             patch("bp_app.report_view.filedialog.asksaveasfilename", return_value=str(destination)), \
             patch("bp_app.report_view.messagebox.showinfo"):
            dialog.save()
        self.assertEqual(destination.read_bytes(), expected)
        previews = tuple(dialog.preview_files)
        self.assertTrue(dialog.close())
        self.assertTrue(all(not path.exists() for path in previews))

    def test_preview_error_and_failed_save_do_not_appear_successful(self):
        self.populate()
        root = tk.Tk()
        root.withdraw()
        self.addCleanup(root.destroy)
        icons = (create_calendar_icon(root, "#315d8a"), create_calendar_icon(root, "#999999"))
        dialog = ReportDialog(root, self.database, parse_custom_date, center_window, icons)
        with patch("bp_app.report_view.load_report_data", side_effect=ValueError("Invalid patient")), \
             patch("bp_app.report_view.messagebox.showerror") as error:
            dialog.preview()
        error.assert_called_once()
        self.assertIsNone(dialog.preview_bytes)
        self.assertEqual(str(dialog.save_button["state"]), "disabled")
        with patch("bp_app.report_view.open_report_file"):
            dialog.preview()
        destination = Path(self.folder.name) / "existing.pdf"
        destination.write_bytes(b"existing file")
        with patch("bp_app.report_view.messagebox.askyesno", return_value=True), \
             patch("bp_app.report_view.filedialog.asksaveasfilename", return_value=str(destination)), \
             patch("bp_app.report_view.os.replace", side_effect=OSError("disk failure")), \
             patch("bp_app.report_view.messagebox.showerror") as error:
            dialog.save()
        error.assert_called_once()
        self.assertEqual(destination.read_bytes(), b"existing file")
        self.assertFalse(list(Path(self.folder.name).glob(".MeaTabularBP-save-*.tmp")))
        self.assertTrue(dialog.close())

    def test_report_warns_before_previewing_inconsistent_measurements(self):
        self.populate()
        archive_readings(self.database, [("2026-01-01 10:00:00", 80, 100, 65, 0, 0)])
        root = tk.Tk()
        root.withdraw()
        self.addCleanup(root.destroy)
        icons = (create_calendar_icon(root, "#315d8a"), create_calendar_icon(root, "#999999"))
        dialog = ReportDialog(root, self.database, parse_custom_date, center_window, icons)
        dialog.period.set("Custom")
        dialog.start.set("01/01/2026")
        dialog.end.set("02/01/2026")
        with patch("bp_app.report_view.messagebox.askyesno", return_value=False) as confirm:
            dialog.preview()
        self.assertIn("not a diagnosis", confirm.call_args.args[1])
        self.assertIsNone(dialog.preview_bytes)
        self.assertFalse(preview_root(self.database).exists())
        with (
            patch("bp_app.report_view.messagebox.askyesno", return_value=True),
            patch("bp_app.report_view.open_report_file"),
        ):
            dialog.preview()
        self.assertIsNotNone(dialog.preview_bytes)
        self.assertTrue(dialog.close())


if __name__ == "__main__":
    unittest.main()
