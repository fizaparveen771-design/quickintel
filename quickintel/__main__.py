"""Run with python -m quickintel. Add --load-neon to load and reconcile PostgreSQL."""

import argparse
import json
import sys
from pathlib import Path
from tempfile import NamedTemporaryFile

from .analysis import build_report
from .prepare import local_facts, prepare


ROOT = Path(__file__).resolve().parents[1]


def write_atomic(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(mode="w", encoding="utf-8", newline="\n", dir=path.parent, delete=False) as temp:
        pending = Path(temp.name)
        try:
            temp.write(value)
        except BaseException:
            temp.close()
            pending.unlink(missing_ok=True)
            raise
    try:
        pending.replace(path)
    finally:
        pending.unlink(missing_ok=True)


def plotly_report(report, path):
    import plotly.graph_objects as go
    from plotly.subplots import make_subplots

    all_data = report["periods"]["all"]
    trend = all_data["trend"]
    categories = all_data["categories"]
    scatter = all_data["distanceDensity"]
    chart = make_subplots(rows=2, cols=2, subplot_titles=(
        "Monthly order volume", "Demand by weekday and hour", "Delivered sales by category",
        "Distance and delivery duration (binned)"))
    chart.add_scatter(x=[row["month"] for row in trend], y=[row["orders"] for row in trend],
                      mode="lines+markers", row=1, col=1)
    chart.add_heatmap(z=all_data["heatmap"], x=list(range(24)), y=["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"],
                      colorscale="Blues", showscale=False, row=1, col=2)
    chart.add_bar(x=[row["name"] for row in categories], y=[row["sales"] for row in categories], row=2, col=1)
    chart.add_scatter(x=[row["x"] for row in scatter], y=[row["y"] for row in scatter], mode="markers",
                      marker={"size": [min(25, 3 + row["count"] ** 0.5) for row in scatter], "opacity": .65},
                      text=[f'{row["count"]} deliveries' for row in scatter], row=2, col=2)
    chart.update_xaxes(title_text="Distance (km)", row=2, col=2)
    chart.update_yaxes(title_text="Duration (minutes)", row=2, col=2)
    chart.update_yaxes(title_text="INR", row=2, col=1)
    chart.update_yaxes(autorange="reversed", row=1, col=2)
    chart.update_layout(template="plotly_white", height=850, showlegend=False, title="QuickIntel | Analytical charts")
    write_atomic(path, chart.to_html(include_plotlyjs=True))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=ROOT / "Data", help="Source CSV directory")
    parser.add_argument("--output", type=Path, default=ROOT / "site" / "assets", help="Dashboard asset directory")
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--load-neon", action="store_true", help="Migrate, load the snapshot, and reconcile against PostgreSQL")
    modes.add_argument("--migrate", action="store_true", help="Apply pending PostgreSQL schema migrations only")
    parser.add_argument("--plotly", action="store_true", help="Generate a standalone report in reports/")
    args = parser.parse_args()
    try:
        if args.migrate:
            from .database import migrate_database
            applied = migrate_database()
            print("Applied migrations: " + ", ".join(applied) if applied else "Database migrations are up to date.")
            return 0
        tables, quality = prepare(args.data)
        facts = local_facts(tables)
        source = "Validated CSV snapshot"
        if args.load_neon:
            from .database import load_and_analyze
            facts = load_and_analyze(tables, facts)
            source = "Neon PostgreSQL reconciled with CSV"
        report = build_report(facts, tables, quality, source)
        payload = json.dumps(report, ensure_ascii=True, allow_nan=False, separators=(",", ":"))
        if args.plotly:
            plotly_report(report, ROOT / "reports" / "analysis.html")
        write_atomic(args.output / "report.json", payload + "\n")
        write_atomic(args.output / "report-data.js", "window.QUICKINTEL_REPORT = " + payload + ";\n")
    except (ValueError, OSError) as error:
        print(f"QuickIntel: {error}", file=sys.stderr)
        return 1
    print(f"Exported {len(facts):,} orders from {source} to {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
