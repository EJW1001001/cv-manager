"""FastAPI dependencies."""

from Database.database import Database

_db_instance: Database | None = None


def get_db() -> Database:
    """Return the process-wide :class:`Database`, connecting lazily on first use.

    A single shared connection is enough for this single-user local app; SQLite access
    is serialised by a lock inside ``Database``. Tests override this dependency.
    """
    global _db_instance
    if _db_instance is None:
        _db_instance = Database()
    return _db_instance
