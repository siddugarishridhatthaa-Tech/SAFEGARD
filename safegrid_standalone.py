"""
================================================================================
  GUARDNEXA-SAFETY / SAFEGRID — STANDALONE LAUNCHER
================================================================================
  Thin launcher around the modular FastAPI application (`backend.app.main:app`)
  to keep a single source of truth with zero duplicated business logic.

  Run anywhere with:
    python safegrid_standalone.py
================================================================================
"""
import os
import uvicorn

from backend.app.database import init_db
from backend.app.seed_data import seed_database
from backend.app.main import app  # Re-exported for `uvicorn safegrid_standalone:app`


def main():
    init_db()
    seed_database()
    host = os.getenv("HOST", "127.0.0.1")
    port = int(os.getenv("PORT", "8000"))
    print(f"Starting GuardNexa-safety at http://{host}:{port}")
    uvicorn.run(app, host=host, port=port)


if __name__ == "__main__":
    main()
