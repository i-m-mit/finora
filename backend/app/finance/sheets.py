"""Bounded, in-memory CSV and single-sheet XLSX reader. Numeric XML stays text."""

import base64
import csv
import io
import re
from zipfile import ZipFile

from defusedxml.ElementTree import fromstring

from app.finance.schemas import Problem

ROWS = 5100
COLUMNS = 80


def decode(data: str, limit: int) -> bytes:
    try:
        raw = base64.b64decode(data, validate=True)
    except ValueError:
        raise Problem("File content could not be decoded.") from None
    if not raw or len(raw) > limit:
        raise Problem("File is empty or exceeds the size limit.")
    return raw


def check_row(row: list[str]) -> None:
    if len(row) > COLUMNS or any(len(s) > 2000 or "\x00" in s for s in row):
        raise Problem("Use up to 80 columns and 2,000 characters per cell.")


def xlsx(raw: bytes) -> dict[int, list[str]]:
    rows: dict[int, list[str]] = {}
    with ZipFile(io.BytesIO(raw)) as archive:
        names = archive.namelist()
        if (
            len(names) > 200
            or len(set(names)) != len(names)
            or sum(f.file_size for f in archive.infolist()) > 16_000_000
        ):
            raise Problem("The expanded workbook exceeds safe import limits.")
        if any(n.endswith(".bin") or "externalLinks/" in n for n in names):
            raise Problem("Remove macros and external links before importing.")
        book = fromstring(archive.read("xl/workbook.xml"))
        if len(book.findall(".//{*}sheet")) != 1:
            raise Problem("Export the statement as one worksheet.")
        props = book.find("{*}workbookPr")
        if props is not None and props.get("date1904") in ("true", "1"):
            raise Problem("Convert 1904-system dates to text before importing.")
        strings = []
        if "xl/sharedStrings.xml" in names:
            table = fromstring(archive.read("xl/sharedStrings.xml"))
            strings = [
                "".join(t.text or "" for t in s.iterfind(".//{*}t"))
                for s in table.findall("{*}si")
            ]
        sheet = fromstring(archive.read("xl/worksheets/sheet1.xml"))
        # Bound resolved cells too: repeated shared-string references can expand
        # well beyond both the ZIP and uncompressed XML sizes.
        remaining = 8_000_000
        for line in sheet.iterfind("{*}sheetData/{*}row"):
            idx = int(line.attrib["r"])
            if not 1 <= idx <= ROWS or idx in rows:
                raise Problem("Invalid worksheet row number or too many rows.")
            row: list[str] = []
            for cell in line.findall("{*}c"):
                if cell.find("{*}f") is not None:
                    raise Problem("Formula found. Export values only before importing.")
                match = re.fullmatch("([A-Z]{1,2})([0-9]+)", cell.attrib["r"])
                if not match or match[2] != str(idx):
                    raise Problem("Invalid column reference.")
                col = 0
                for letter in match[1]:
                    col = col * 26 + ord(letter) - 64
                if not len(row) < col <= COLUMNS:
                    raise Problem("Invalid column order or more than 80 columns.")
                row.extend([""] * (col - len(row)))
                val = cell.findtext("{*}v") or ""
                kind = cell.get("t")
                if kind == "s":
                    if not val.isdecimal():
                        raise Problem("Invalid string reference.")
                    val = strings[int(val)]
                elif kind == "inlineStr":
                    val = "".join(t.text or "" for t in cell.iterfind(".//{*}t"))
                elif kind in ("e", "b"):
                    raise Problem("Remove spreadsheet errors and Boolean cells.")
                remaining -= len(val.encode("utf-8"))
                if remaining < 0:
                    raise Problem("The workbook contains too much cell text.")
                row[-1] = val
            check_row(row)
            rows[idx] = row
    return rows


def read(raw: bytes, filename: str) -> dict[int, list[str]]:
    try:
        if filename.lower().endswith(".xlsx") and raw.startswith(b"PK"):
            return xlsx(raw)
        if not filename.lower().endswith(".csv") or raw.startswith(b"PK"):
            raise Problem("Choose a UTF-8 CSV or an XLSX workbook.")
        data = raw.decode("utf-8-sig")
        try:
            sep = csv.Sniffer().sniff(data[:4096], delimiters=",;\t|").delimiter
        except csv.Error:
            sep = ","
        rows = {}
        for idx, row in enumerate(
            csv.reader(io.StringIO(data, newline=""), delimiter=sep, strict=True), 1
        ):
            if idx > ROWS:
                raise Problem(
                    "Please split large statements into fewer than 5,000 rows."
                )
            check_row(row)
            rows[idx] = row
        return rows
    except Problem:
        raise
    except Exception:
        raise Problem(
            "Unreadable file. Use a UTF-8 CSV or a single, unprotected XLSX worksheet."
        ) from None
