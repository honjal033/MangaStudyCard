"""core / database: explicit application services; no process-wide reader globals."""
import sqlite3

def db(app):
    return sqlite3.connect(app.DATA / "reader.sqlite")
