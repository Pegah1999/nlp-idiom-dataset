import glob
import os
import re
import sys

from openpyxl import Workbook
from openpyxl.styles import Font

BASE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(BASE, "data")
OUT = os.path.join(BASE, "Dataset_v2.xlsx")

BAD = ("nbsp", "skip", "duplicate", "?")


def clean(field):
    return re.sub(r"\s+", " ", field).strip()


def load():
    rows, dropped, seen = [], [], set()
    for path in sorted(glob.glob(os.path.join(DATA, "part*.tsv"))):
        with open(path, encoding="utf-8") as fh:
            for num, line in enumerate(fh, 1):
                line = line.rstrip("\n")
                if not line.strip():
                    continue
                fields = line.split("\t")
                name = "%s:%d" % (os.path.basename(path), num)
                # repair one extra empty field (triple tab typo)
                while len(fields) == 6 and "" in fields[2:5]:
                    fields.pop(fields.index("", 2))
                if len(fields) != 5:
                    dropped.append((name, "fields=%d" % len(fields), line))
                    continue
                fields = [clean(f) for f in fields]
                if any(b in line.lower() for b in BAD):
                    dropped.append((name, "placeholder", line))
                    continue
                hindi, english, persian, literal, sentiment = fields
                if not hindi or not english:
                    dropped.append((name, "missing hindi/english", line))
                    continue
                if hindi in seen:
                    dropped.append((name, "duplicate hindi", line))
                    continue
                seen.add(hindi)
                rows.append(fields)
    return rows, dropped


def build(rows):
    wb = Workbook()
    ws = wb.active
    ws.title = "Sheet1"
    headers = ["Hindi", "English", "Persian", "Literal translation", "Sentiment"]
    ws.append(headers)
    for row in rows:
        ws.append(row)
    for row in ws.iter_rows():
        for cell in row:
            cell.font = Font(name="Arial")
    for col, width in (("A", 35.75), ("B", 28.88), ("C", 39.63), ("D", 23.75)):
        ws.column_dimensions[col].width = width
    ws.row_dimensions[1].height = 24.0
    wb.save(OUT)


rows, dropped = load()
build(rows)
print("rows written:", len(rows))
print("rows dropped:", len(dropped))
for name, reason, line in dropped:
    print("  DROP", name, reason, "|", line[:110])
