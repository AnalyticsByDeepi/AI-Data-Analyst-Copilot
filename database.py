"""database.py - MySQL connection and read-only query execution."""
from decimal import Decimal

import mysql.connector
import pandas as pd

from config import DB_CONFIG, TABLES


def get_connection():
    """Open a MySQL connection and force the session into READ ONLY mode (safety layer 2)."""
    conn = mysql.connector.connect(**DB_CONFIG)
    cur = conn.cursor()
    cur.execute("SET SESSION TRANSACTION READ ONLY")
    cur.close()
    return conn


def _to_dataframe(rows, columns):
    df = pd.DataFrame(rows, columns=columns)
    for c in df.columns:   # MySQL DECIMAL arrives as Python Decimal; charts and maths need float
        if df[c].dtype == object and df[c].notna().any() and df[c].dropna().map(lambda v: isinstance(v, Decimal)).all():
            df[c] = df[c].astype(float)
    return df


def run_query(sql):
    """Run one trusted, internal SELECT (not used for LLM-generated SQL)."""
    conn = get_connection()
    try:
        cur = conn.cursor()
        cur.execute(sql)
        rows = cur.fetchall()
        columns = [d[0] for d in cur.description]
        cur.close()
    finally:
        conn.close()
    return _to_dataframe(rows, columns)


def execute_validated(sql):
    """Run an ALREADY VALIDATED query with a time limit, checking it first with EXPLAIN."""
    conn = get_connection()
    try:
        cur = conn.cursor()
        try:
            cur.execute("SET SESSION MAX_EXECUTION_TIME=15000")   # 15 seconds
        except Exception:
            pass
        cur.execute("EXPLAIN " + sql)        # catches unknown columns and syntax errors without running the query
        cur.fetchall()
        cur.execute(sql)
        rows = cur.fetchall()
        columns = [d[0] for d in cur.description]
        cur.close()
    finally:
        conn.close()
    return _to_dataframe(rows, columns)


def classify_db_error(e):
    """Separate 'database is down' from 'the query is wrong'."""
    errno = getattr(e, "errno", None)
    if errno in (1045, 2002, 2003, 2006, 2013) or isinstance(e, mysql.connector.errors.InterfaceError):
        return "DB_UNAVAILABLE"
    return "SQL_ERROR"


def short_reason(e):
    return str(e).split("\n")[0][:200]


def database_status():
    """Used by the app sidebar: is MySQL reachable, and how many rows are in each table?"""
    try:
        conn = get_connection()
        try:
            cur = conn.cursor()
            counts = {}
            for t in TABLES:
                cur.execute(f"SELECT COUNT(*) FROM {t}")
                counts[t] = int(cur.fetchone()[0])
            cur.close()
        finally:
            conn.close()
        return {"ok": True, "tables": counts, "message": "Connected"}
    except Exception:
        return {"ok": False, "tables": {}, "message": "Database connection failed. Please check MySQL configuration."}
