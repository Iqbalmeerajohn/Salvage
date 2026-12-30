"""Every Postgres table must be closed to Supabase's public web API."""
import re

from salvage import db


def test_row_security_covers_every_table():
    created = re.findall(r"CREATE TABLE IF NOT EXISTS (\w+)", db._SCHEMA_PG)
    block = db._SCHEMA_PG.split("DO $$")[1]
    assert len(created) == 7
    assert "ENABLE ROW LEVEL SECURITY" in block
    assert all(f"'{name}'" in block for name in created)
    assert "ROW LEVEL SECURITY" not in db._SCHEMA_SQLITE
