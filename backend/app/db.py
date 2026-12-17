"""Database connection. Postgres in Docker, SQLite for a quick local run."""
import os
from pathlib import Path

from sqlalchemy import create_engine

ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = Path(os.environ.get("DATA_DIR", ROOT / "data"))
DATABASE_URL = os.environ.get("DATABASE_URL", f"sqlite:///{ROOT / 'backend' / 'destila.db'}")

engine = create_engine(DATABASE_URL, future=True)
