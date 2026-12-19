"""Applies supabase/schema.sql to the project through the Supabase Management API.

The file is idempotent and was verified twice-over against a real Postgres (see
engine/tests/test_schema_sql.py). It is sent as ONE query, so Postgres runs it as a single
transaction: if any statement fails, nothing is applied. Never prints the token.
"""
import os
import sys
import pathlib
import requests

REF = os.environ.get("PROJECT_REF", "upnxvtwsscchftwmtapm")
TOKEN = os.environ["SUPABASE_ACCESS_TOKEN"]
SQL = pathlib.Path(__file__).resolve().parents[2] / "supabase" / "schema.sql"


def query(sql: str):
    r = requests.post(f"https://api.supabase.com/v1/projects/{REF}/database/query",
                      headers={"Authorization": f"Bearer {TOKEN}", "Content-Type": "application/json"},
                      json={"query": sql}, timeout=120)
    if r.status_code >= 300:
        print(f"apply_schema: HTTP {r.status_code}: {r.text[:1500]}")
        sys.exit(1)
    return r.json()


if __name__ == "__main__":
    query(SQL.read_text(encoding="utf-8"))
    print("apply_schema: schema.sql applied (single transaction)")
    print("schema_version:", query("select version from schema_version order by version"))
    tables = query("select table_name from information_schema.tables where table_schema='public' order by 1")
    print("public tables:", len(tables), sorted(t["table_name"] for t in tables))
    print("weekly_picks has pick_of_week:", bool(query(
        "select 1 from information_schema.columns where table_name='weekly_picks' and column_name='pick_of_week'")))
