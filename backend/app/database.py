from contextlib import contextmanager
from sqlalchemy import create_engine, event, inspect, text
from sqlalchemy.orm import declarative_base, sessionmaker

from .config import get_settings

settings = get_settings()
DATABASE_URL = settings.resolved_database_url

is_sqlite = DATABASE_URL.startswith("sqlite")

engine_kwargs = {
    "pool_pre_ping": True,
}
if is_sqlite:
    engine_kwargs["connect_args"] = {"check_same_thread": False, "timeout": 30}

engine = create_engine(DATABASE_URL, **engine_kwargs)

if is_sqlite:
    @event.listens_for(engine, "connect")
    def _set_sqlite_pragma(dbapi_connection, _connection_record):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA journal_mode=WAL;")
        cursor.execute("PRAGMA synchronous=NORMAL;")
        cursor.execute("PRAGMA foreign_keys=ON;")
        cursor.close()

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


@contextmanager
def db_session():
    db = SessionLocal()
    try:
        yield db
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


def ensure_schema_migrations() -> None:
    """Safely add new columns to existing SQLite/Postgres tables without wiping data."""
    try:
        insp = inspect(engine)
        tables = set(insp.get_table_names())
        with engine.begin() as conn:
            if "companies" in tables:
                cols = {c["name"] for c in insp.get_columns("companies")}
                if "hires_from_india_policy" not in cols:
                    conn.execute(text("ALTER TABLE companies ADD COLUMN hires_from_india_policy VARCHAR(40) NOT NULL DEFAULT 'india_office'"))
                if "hires_from_india_reason" not in cols:
                    conn.execute(text("ALTER TABLE companies ADD COLUMN hires_from_india_reason VARCHAR(260) NOT NULL DEFAULT ''"))
            if "jobs" in tables:
                jcols = {c["name"] for c in insp.get_columns("jobs")}
                if "is_foreign_remote_ai" not in jcols:
                    conn.execute(text("ALTER TABLE jobs ADD COLUMN is_foreign_remote_ai BOOLEAN NOT NULL DEFAULT 0"))
                if "ai_leverage_score" not in jcols:
                    conn.execute(text("ALTER TABLE jobs ADD COLUMN ai_leverage_score INTEGER NOT NULL DEFAULT 0"))
                if "ai_income_category" not in jcols:
                    conn.execute(text("ALTER TABLE jobs ADD COLUMN ai_income_category VARCHAR(64) NOT NULL DEFAULT ''"))
                if "ai_workflow_playbook" not in jcols:
                    conn.execute(text("ALTER TABLE jobs ADD COLUMN ai_workflow_playbook VARCHAR(300) NOT NULL DEFAULT ''"))
                if "is_dubai_uae" not in jcols:
                    conn.execute(text("ALTER TABLE jobs ADD COLUMN is_dubai_uae BOOLEAN NOT NULL DEFAULT 0"))
                if "is_dubai_finance" not in jcols:
                    conn.execute(text("ALTER TABLE jobs ADD COLUMN is_dubai_finance BOOLEAN NOT NULL DEFAULT 0"))
                if "dubai_role_category" not in jcols:
                    conn.execute(text("ALTER TABLE jobs ADD COLUMN dubai_role_category VARCHAR(64) NOT NULL DEFAULT ''"))
                if "is_emiratisation_only" not in jcols:
                    conn.execute(text("ALTER TABLE jobs ADD COLUMN is_emiratisation_only BOOLEAN NOT NULL DEFAULT 0"))
    except Exception:
        pass
