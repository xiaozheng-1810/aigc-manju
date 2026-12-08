"""R8-T2 价表校准回写（管理操作，非运行时写者）：python scripts/set-price.py <provider> <rate>"""
import sqlite3
import sys
from pathlib import Path

db = Path(__file__).resolve().parents[1] / "data" / "manju.db"
prov, rate = sys.argv[1], float(sys.argv[2])
with sqlite3.connect(db) as c:
    n = c.execute("UPDATE price_table SET credit_per_unit=? WHERE provider=?", (rate, prov)).rowcount
print(f"OK  {prov} -> {rate} ({n} row)")