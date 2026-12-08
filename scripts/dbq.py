"""只读查询 helper：python scripts/dbq.py "<SQL>" → 打印首行首列（冒烟脚本取 runNo/指纹用）。"""

import sqlite3
import sys

c = sqlite3.connect("file:D:/dev/ideaWork/aigc-manju/data/manju.db?mode=ro", uri=True)
row = c.execute(sys.argv[1]).fetchone()
print(row[0] if row else "")