import sqlite3
import tempfile
import unittest
from contextlib import closing
from datetime import date, datetime
from pathlib import Path
from unittest.mock import patch

from bp_app.automatic_sessions import AutomaticSessionSettings, load_settings, save_settings
from bp_app.csv_import import ImportReading, ImportRow, preview_import, save_import
from bp_app.deleted_readings import delete_reading, list_deleted_readings, reading_to_delete, restore_reading
from bp_app.home_assessment import load_assessment_readings
from bp_app.manual_entry import ManualEntryConflictError, ManualMeasurement, save_manual_measurements
from bp_app.notes import NoteConflictError, load_note, save_note
from bp_app.paths import prepare_database_path
from bp_app.schema import connect_database, initialize_database, migrate_v12_to_v13, validate_current_database
from bp_app.sessions import (
    assign_readings, change_session_status, create_session, delete_session, list_session_readings,
    load_session_workspace,
)
from bp_app.storage import archive_readings, load_archive
from tests import remove_recoverable_readings_schema


FIRST = ("2026-01-01 08:00:00", 120, 80, 60, 0, 0)
SECOND = ("2026-01-01 08:02:00", 140, 90, 70, 0, 0)


class DeletedReadingTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.database = Path(self.folder.name) / "readings.sqlite3"
        archive_readings(self.database, (FIRST, SECOND))

    def completed_session(self):
        session_id = create_session(self.database, "2026-01-01", "morning")
        assign_readings(self.database, session_id, (FIRST[0], SECOND[0]))
        session = load_session_workspace(self.database)[0][0]
        change_session_status(self.database, session, "completed")
        return session_id

    def test_completed_session_notes_sync_and_restore(self):
        session_id = self.completed_session()
        saved = save_note(self.database, load_note(self.database, FIRST[0]), "Keep this note")
        delete_reading(self.database, reading_to_delete(self.database, FIRST[0]))
        sessions, readings = load_session_workspace(self.database)
        self.assertEqual([(s.session_id, s.status, s.reading_count, s.systolic_sum) for s in sessions],
                         [(session_id, "completed", 1, 140)])
        self.assertEqual([r.timestamp for r in readings], [SECOND[0]])
        self.assertEqual([r[0] for r in load_archive(self.database)], [SECOND[0]])
        self.assertEqual([r[0] for r in list_session_readings(self.database, "morning")], [SECOND[0]])
        self.assertEqual(len(load_assessment_readings(self.database, date(2026, 1, 1), date(2026, 1, 1))), 1)
        with self.assertRaises(NoteConflictError):
            save_note(self.database, saved, "A stale edit")
        _, added, duplicates, conflicts = archive_readings(self.database, (FIRST,))
        self.assertEqual((added, duplicates, conflicts), (0, 1, 0))
        with self.assertRaisesRegex(sqlite3.IntegrityError, "Restore deleted readings"):
            delete_session(self.database, sessions[0])

        delete_reading(self.database, reading_to_delete(self.database, SECOND[0]))
        self.assertEqual(load_session_workspace(self.database), ((), ()))
        self.assertEqual(len(list_deleted_readings(self.database)), 2)
        restore_reading(self.database, saved.reading_id)
        sessions, readings = load_session_workspace(self.database)
        self.assertEqual([(s.session_id, s.status, s.reading_count) for s in sessions],
                         [(session_id, "completed", 1)])
        self.assertEqual(load_note(self.database, FIRST[0]).text, "Keep this note")
        restore_reading(self.database, list_deleted_readings(self.database)[0][0])
        self.assertEqual(load_session_workspace(self.database)[0][0].reading_count, 2)
        self.assertEqual(len(readings), 1)

    def test_stale_session_snapshot_cannot_delete_changed_reading(self):
        session_id = create_session(self.database, "2026-01-01", "morning")
        assign_readings(self.database, session_id, (FIRST[0],))
        candidate = reading_to_delete(self.database, FIRST[0])
        assign_readings(self.database, session_id, (SECOND[0],))
        with self.assertRaisesRegex(ValueError, "changed"):
            delete_reading(self.database, candidate)
        self.assertEqual(len(load_archive(self.database)), 2)
        self.assertEqual(list_deleted_readings(self.database), ())

    def test_imports_cannot_recreate_deleted_readings(self):
        delete_reading(self.database, reading_to_delete(self.database, FIRST[0]))
        measurement = ManualMeasurement(datetime(2026, 1, 1, 8), 120, 80, 60)
        with self.assertRaises(ManualEntryConflictError):
            save_manual_measurements(self.database, [measurement])
        row = ImportRow(2, ImportReading(measurement, 0, 0, ""))
        self.assertEqual(preview_import(self.database, [row])[0].status, "Duplicate")
        self.assertEqual(save_import(self.database, [row])[0].status, "Duplicate")
        self.assertEqual([row[0] for row in load_archive(self.database)], [SECOND[0]])

    def test_deleted_automatic_session_does_not_capture_new_readings(self):
        save_settings(self.database, load_settings(self.database), AutomaticSessionSettings(True, "07:00", "23:00"))
        archive_readings(self.database, [("2026-01-02 08:00:00", 120, 80, 60, 0, 0)])
        original = load_session_workspace(self.database)[0][0]
        candidate = reading_to_delete(self.database, "2026-01-02 08:00:00")
        delete_reading(self.database, candidate)
        archive_readings(self.database, [("2026-01-02 08:02:00", 130, 85, 65, 0, 0)])
        sessions = load_session_workspace(self.database)[0]
        self.assertEqual(len(sessions), 1)
        self.assertNotEqual(sessions[0].session_id, original.session_id)
        restore_reading(self.database, candidate.reading_id)
        self.assertEqual(len(load_session_workspace(self.database)[0]), 2)

    def test_v12_migration_creates_backup_and_preserves_readings(self):
        with closing(connect_database(self.database)) as connection:
            with connection:
                connection.execute("DROP TABLE agreed_targets")
                remove_recoverable_readings_schema(connection)
                connection.execute("PRAGMA user_version = 12")
        initialize_database(self.database)
        validate_current_database(self.database)
        self.assertEqual(len(load_archive(self.database)), 2)
        backup = next(Path(self.folder.name).glob("readings.pre-deleted-readings-*.sqlite3"))
        with closing(sqlite3.connect(backup)) as connection:
            self.assertEqual(connection.execute("PRAGMA user_version").fetchone()[0], 12)
            self.assertEqual(connection.execute("SELECT COUNT(*) FROM readings").fetchone()[0], 2)
        destination = prepare_database_path(Path(self.folder.name) / "new-home", Path(self.folder.name))
        self.assertEqual((destination.parent / backup.name).read_bytes(), backup.read_bytes())

    def test_failed_v12_migration_rolls_back(self):
        with closing(connect_database(self.database)) as connection, connection:
            connection.execute("DROP TABLE agreed_targets")
            remove_recoverable_readings_schema(connection)
            connection.execute("PRAGMA user_version = 12")

        def fail(connection):
            migrate_v12_to_v13(connection)
            raise sqlite3.DatabaseError("Migration failed")

        with patch("bp_app.schema.migrate_v12_to_v13", side_effect=fail):
            with self.assertRaisesRegex(sqlite3.DatabaseError, "Migration failed"):
                initialize_database(self.database)
        with closing(connect_database(self.database)) as connection:
            self.assertEqual(connection.execute("PRAGMA user_version").fetchone()[0], 12)
            self.assertIsNone(connection.execute(
                "SELECT name FROM sqlite_master WHERE name = 'deleted_readings'"
            ).fetchone())
            self.assertEqual(connection.execute("SELECT COUNT(*) FROM readings").fetchone()[0], 2)
        initialize_database(self.database)
        validate_current_database(self.database)
