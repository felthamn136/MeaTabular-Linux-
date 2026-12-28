"""Recoverable removal of readings and their session assignments."""

from contextlib import closing
from dataclasses import dataclass
from typing import Optional

from .schema import connect_database, database_available, initialize_database


@dataclass(frozen=True)
class ReadingToDelete:
    reading_id: int
    timestamp: str
    systolic: int
    diastolic: int
    pulse: int
    session_id: Optional[int]
    session_revision: Optional[str]
    session_count: int


def _reading_to_delete(connection, timestamp):
    row = connection.execute(
        """SELECT r.reading_id, r.datetime, r.sys, r.dia, r.bpm, s.session_id, s.revision,
                  (SELECT COUNT(*) FROM session_readings other
                   JOIN active_readings active ON active.reading_id = other.reading_id
                   WHERE other.session_id = s.session_id)
           FROM active_readings r
           LEFT JOIN session_readings sr ON sr.reading_id = r.reading_id
           LEFT JOIN sessions s ON s.session_id = sr.session_id
           WHERE r.datetime = ?""",
        (timestamp,),
    ).fetchone()
    if row is None:
        raise ValueError("This reading is no longer available. Refresh Measurement History.")
    return ReadingToDelete(*row)


def reading_to_delete(database, timestamp):
    if not database.is_file():
        raise FileNotFoundError(f"Readings database not found: {database}")
    initialize_database(database)
    with closing(connect_database(database, read_only=True)) as connection:
        return _reading_to_delete(connection, timestamp)


def delete_reading(database, snapshot: ReadingToDelete):
    if not database.is_file():
        raise FileNotFoundError(f"Readings database not found: {database}")
    initialize_database(database)
    with closing(connect_database(database)) as connection:
        with connection:
            connection.execute("BEGIN IMMEDIATE")
            if _reading_to_delete(connection, snapshot.timestamp) != snapshot:
                raise ValueError("The reading or its session changed. Refresh and try again.")
            connection.execute("INSERT INTO deleted_readings (reading_id) VALUES (?)", (snapshot.reading_id,))


def list_deleted_readings(database):
    if not database_available(database):
        return ()
    initialize_database(database)
    with closing(connect_database(database, read_only=True)) as connection:
        return tuple(connection.execute(
            """SELECT r.reading_id, r.datetime, r.sys, r.dia, r.bpm, d.deleted_utc
               FROM deleted_readings d JOIN readings r ON r.reading_id = d.reading_id
               ORDER BY d.deleted_utc DESC, r.reading_id DESC"""
        ))


def restore_reading(database, reading_id):
    if not database.is_file():
        raise FileNotFoundError(f"Readings database not found: {database}")
    initialize_database(database)
    with closing(connect_database(database)) as connection:
        with connection:
            connection.execute("BEGIN IMMEDIATE")
            cursor = connection.execute("DELETE FROM deleted_readings WHERE reading_id = ?", (reading_id,))
            if cursor.rowcount != 1:
                raise ValueError("This reading is no longer in Recently Deleted. Refresh and try again.")
