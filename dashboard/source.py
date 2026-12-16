"""Where the dashboard gets its data: the running Dost program's API, and its database
(read only)."""

from __future__ import annotations

import argparse
import sqlite3
from pathlib import Path

import pandas as pd
import requests
import streamlit as st
import yaml

ROOT = Path(__file__).resolve().parent.parent

with open(ROOT / "app" / "config.yaml", encoding="utf-8") as f:
    CFG = yaml.safe_load(f)
API = f"http://{CFG['api']['host']}:{CFG['api']['port']}"

_parser = argparse.ArgumentParser()
_parser.add_argument("--db", type=Path, help="database file (default: the running program's)")
ARGS, _ = _parser.parse_known_args()


def api_get(path: str):
    """The reply, or None if the Dost program can't be reached."""
    try:
        r = requests.get(API + path, timeout=(0.3, 4))   # connect, read
        r.raise_for_status()
        return r.json()
    except (requests.RequestException, ValueError):
        return None


def api_post(path: str, body: dict | None = None) -> tuple[dict | None, str | None]:
    """-> (reply, None) or (None, what went wrong)"""
    try:
        r = requests.post(API + path, json=body, timeout=40)
    except requests.RequestException:
        return None, "The Dost program can't be reached. Is app/main.py running?"
    if not r.ok:
        try:
            detail = r.json().get("detail")
        except ValueError:
            detail = None
        return None, f"{detail if isinstance(detail, str) else 'Request refused'} (HTTP {r.status_code})"
    return r.json(), None


@st.cache_data(ttl=5, show_spinner=False)
def db_path() -> Path:
    if ARGS.db:
        return ARGS.db
    health = api_get("/health")     # the running program knows which file it writes
    return Path(health["database"]) if health else ROOT / CFG["db"]["path"]


def query(sql: str) -> pd.DataFrame:
    """Reads the database without ever writing to it. Empty if there is none yet."""
    path = db_path()
    if not path.is_file():
        return pd.DataFrame()
    con = sqlite3.connect(f"{path.resolve().as_uri()}?mode=ro", uri=True, timeout=5)
    try:
        return pd.read_sql_query(sql, con)
    finally:
        con.close()


def csv(table: str) -> bytes:
    # the BOM makes Excel read the degree sign correctly
    return query(f"SELECT * FROM {table} ORDER BY id").to_csv(index=False).encode("utf-8-sig")
