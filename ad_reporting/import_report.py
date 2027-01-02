#!/usr/bin/env python3
"""Import a publisher-exported CSV and calculate CPM from reported metrics only.

This tool never creates impressions, visits, clicks, or revenue. It only imports
rows supplied by an ad network's reporting export.
"""
from __future__ import annotations
import argparse
import csv
import json
import re
import sys
from collections import defaultdict
from datetime import date, datetime, timezone
from decimal import Decimal, InvalidOperation
from pathlib import Path

ALIASES = {
    "date": ["date", "day", "report date", "stat date"],
    "site": ["site", "website", "site url", "domain"],
    "zone": ["zone", "zone name", "placement", "ad unit"],
    "impressions": ["impressions", "impression", "ad impressions", "views"],
    "revenue": ["revenue", "profit", "earnings", "estimated earnings", "publisher revenue"],
}


def norm(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", "", (s or "").strip().lower())


def parse_money(raw: str) -> Decimal:
    value = (raw or "").strip().replace(",", "")
    value = re.sub(r"^[A-Za-z]{3}\s*", "", value)
    value = re.sub(r"[^0-9.\-]", "", value)
    if not value:
        raise ValueError("empty revenue value")
    try:
        amount = Decimal(value)
    except InvalidOperation as exc:
        raise ValueError(f"invalid revenue value: {raw!r}") from exc
    if not amount.is_finite() or amount < 0:
        raise ValueError(f"revenue must be a finite non-negative amount: {raw!r}")
    return amount


def parse_day(raw: str) -> str:
    raw = (raw or "").strip()
    for fmt in ("%Y-%m-%d", "%Y-%m-%d %H:%M:%S", "%m/%d/%Y", "%d/%m/%Y", "%b %d, %Y", "%d %b %Y"):
        try:
            return datetime.strptime(raw, fmt).date().isoformat()
        except ValueError:
            pass
    try:
        return date.fromisoformat(raw[:10]).isoformat()
    except ValueError as exc:
        raise ValueError(f"unsupported date value: {raw!r}; use YYYY-MM-DD or pass a normalized CSV") from exc


def find_column(headers, explicit, field):
    if explicit:
        if explicit not in headers:
            raise ValueError(f"column {explicit!r} not found; available columns: {headers}")
        return explicit
    by_norm = {norm(h): h for h in headers}
    for alias in ALIASES[field]:
        if norm(alias) in by_norm:
            return by_norm[norm(alias)]
    if field in ("site", "zone"):
        return None
    raise ValueError(f"could not identify {field!r} column; pass --{field}-col. Available columns: {headers}")


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("csv_file", type=Path)
    ap.add_argument("--output", type=Path, default=Path("report.json"))
    ap.add_argument("--currency", default="USD", help="Currency used by the publisher export (default: USD)")
    ap.add_argument("--date-col")
    ap.add_argument("--site-col")
    ap.add_argument("--zone-col")
    ap.add_argument("--impressions-col")
    ap.add_argument("--revenue-col")
    args = ap.parse_args()

    with args.csv_file.open("r", encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        if not reader.fieldnames:
            ap.error("CSV has no header row")
        cols = {
            "date": find_column(reader.fieldnames, args.date_col, "date"),
            "site": find_column(reader.fieldnames, args.site_col, "site"),
            "zone": find_column(reader.fieldnames, args.zone_col, "zone"),
            "impressions": find_column(reader.fieldnames, args.impressions_col, "impressions"),
            "revenue": find_column(reader.fieldnames, args.revenue_col, "revenue"),
        }
        daily = defaultdict(lambda: {"impressions": 0, "revenue": Decimal("0"), "sites": set(), "zones": set()})
        rows_seen = 0
        for line_no, row in enumerate(reader, start=2):
            if not any((v or "").strip() for v in row.values()):
                continue
            try:
                day = parse_day(row[cols["date"]])
                imp_raw = (row[cols["impressions"]] or "").strip().replace(",", "")
                if not re.fullmatch(r"\d+", imp_raw):
                    raise ValueError(f"impressions must be a whole non-negative integer: {imp_raw!r}")
                impressions = int(imp_raw)
                revenue = parse_money(row[cols["revenue"]])
            except Exception as exc:
                raise SystemExit(f"CSV row {line_no}: {exc}")
            bucket = daily[day]
            bucket["impressions"] += impressions
            bucket["revenue"] += revenue
            if cols["site"] and row.get(cols["site"]): bucket["sites"].add(row[cols["site"]].strip())
            if cols["zone"] and row.get(cols["zone"]): bucket["zones"].add(row[cols["zone"]].strip())
            rows_seen += 1

    if not rows_seen:
        raise SystemExit("No report rows found; no metrics were generated.")

    records = []
    total_imp = 0
    total_rev = Decimal("0")
    for day in sorted(daily):
        item = daily[day]
        total_imp += item["impressions"]
        total_rev += item["revenue"]
        cpm = (item["revenue"] * 1000 / item["impressions"]) if item["impressions"] else None
        records.append({
            "date": day,
            "impressions": item["impressions"],
            "revenue": float(item["revenue"].quantize(Decimal("0.0001"))),
            "cpm": float(cpm.quantize(Decimal("0.0001"))) if cpm is not None else None,
            "sites": sorted(item["sites"]),
            "zones": sorted(item["zones"]),
        })
    total_cpm = (total_rev * 1000 / total_imp) if total_imp else None
    report = {
        "schema_version": 1,
        "source": "publisher_csv_export",
        "currency": args.currency.upper(),
        "imported_at_utc": datetime.now(timezone.utc).isoformat(),
        "rows_imported": rows_seen,
        "totals": {
            "impressions": total_imp,
            "revenue": float(total_rev.quantize(Decimal("0.0001"))),
            "cpm": float(total_cpm.quantize(Decimal("0.0001"))) if total_cpm is not None else None,
        },
        "daily": records,
        "notice": "Metrics are imported from a publisher report. Page visits and QA checks are not ad impressions.",
    }
    args.output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(f"Imported {rows_seen} report rows -> {args.output}")
    print(f"Reported impressions: {total_imp}; revenue: {report['currency']} {report['totals']['revenue']:.4f}; blended CPM: " + (f"{args.currency.upper()} {report['totals']['cpm']:.4f}" if report['totals']['cpm'] is not None else "N/A (zero impressions)"))

if __name__ == "__main__":
    main()
