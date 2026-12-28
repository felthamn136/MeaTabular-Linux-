"""Application regression tests."""


def remove_recoverable_readings_schema(connection):
    connection.execute("DROP VIEW active_sessions")
    connection.execute("DROP VIEW active_readings")
    for trigger in (
        "deleted_readings_revision_insert", "deleted_readings_revision_delete",
        "sessions_preserve_deleted_readings", "deleted_reading_assignment_delete",
        "deleted_reading_assignment_update",
    ):
        connection.execute(f"DROP TRIGGER {trigger}")
    connection.execute("DROP TABLE deleted_readings")
