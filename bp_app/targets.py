"""Personal blood pressure targets with optimistic concurrency."""

import re
import uuid
from contextlib import closing
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from .schema import connect_database, database_available, initialize_database


class TargetConflictError(RuntimeError):
    """The saved targets changed since they were loaded."""


@dataclass(frozen=True)
class Targets:
    systolic: int
    diastolic: int

    def values(self):
        return (self.systolic, self.diastolic)


@dataclass(frozen=True)
class TargetSnapshot:
    targets: Optional[Targets]
    revision: Optional[str]
    legacy_ranges: Optional[tuple] = None


def validate_targets(targets: Targets):
    if any(type(value) is not int or not 1 <= value <= 9223372036854775807 for value in targets.values()):
        raise ValueError("Enter two positive whole numbers that fit in the database.")
    if targets.systolic <= targets.diastolic:
        raise ValueError("The agreed systolic value must be greater than the diastolic value.")


def parse_targets(values) -> Targets:
    values = tuple(value.strip() for value in values)
    if len(values) != 2 or any(not re.fullmatch(r"[0-9]{1,19}", value) for value in values):
        raise ValueError("Enter both agreed values as positive whole numbers.")
    targets = Targets(*(int(value) for value in values))
    validate_targets(targets)
    return targets


def load_targets(database: Path) -> TargetSnapshot:
    if not database_available(database):
        return TargetSnapshot(None, None)
    initialize_database(database)
    with closing(connect_database(database, read_only=True)) as connection:
        row = connection.execute(
            "SELECT systolic, diastolic, revision FROM agreed_targets WHERE id = 1"
        ).fetchone()
        legacy = connection.execute(
            """SELECT systolic_lower, systolic_upper, diastolic_lower, diastolic_upper
               FROM personal_targets WHERE id = 1"""
        ).fetchone()
    return TargetSnapshot(Targets(*row[:2]) if row else None, row[2] if row else None, legacy)


def save_targets(database: Path, snapshot: TargetSnapshot, targets: Targets) -> TargetSnapshot:
    validate_targets(targets)
    initialize_database(database)
    revision = uuid.uuid4().hex
    with closing(connect_database(database)) as connection:
        with connection:
            if snapshot.revision is None:
                cursor = connection.execute(
                    """INSERT INTO agreed_targets (id, systolic, diastolic, revision)
                       SELECT 1, ?, ?, ?
                       WHERE NOT EXISTS (SELECT 1 FROM agreed_targets WHERE id = 1)""",
                    (*targets.values(), revision),
                )
            else:
                cursor = connection.execute(
                    """UPDATE agreed_targets
                       SET systolic = ?, diastolic = ?, revision = ?,
                           updated_utc = strftime('%Y-%m-%dT%H:%M:%fZ', 'now')
                       WHERE id = 1 AND revision = ?""",
                    (*targets.values(), revision, snapshot.revision),
                )
            if cursor.rowcount != 1:
                raise TargetConflictError(
                    "Agreed values changed in another window. Your entries have been kept; "
                    "use Cancel Changes to reload the saved values."
                )
    return TargetSnapshot(targets, revision, snapshot.legacy_ranges)
