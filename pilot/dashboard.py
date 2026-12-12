"""A static, escaped HTML view of saved evidence. No server or active content."""

from __future__ import annotations

import html
import json
from pathlib import Path
from typing import Any

from pilot.config import Settings
from pilot.reporting import collect_snapshot, write_output

CSS = """
:root { color-scheme: light; font: 15px/1.5 system-ui,sans-serif; color:#243044;
 background:#f3f5f8 }
body { margin:0; padding:32px; max-width:1440px; margin-inline:auto }
h1 { margin:0; font-size:30px; letter-spacing:-.6px } h2 { font-size:21px; margin:28px 0 12px }
h3 { margin:0 0 12px; font-size:17px } p { margin:8px 0 14px } .muted { color:#586779 }
.bar { display:flex; flex-wrap:wrap; gap:12px; margin:24px 0 }
.card { background:white; border:1px solid #dce2e9; border-radius:10px; padding:14px 18px;
 min-width:115px; flex:1 } .card strong { display:block; font-size:23px }
.label { color:#586779; font-size:12px; text-transform:uppercase; letter-spacing:.5px }
.scroll { overflow:auto; background:white; border:1px solid #dce2e9; border-radius:10px }
table { border-collapse:collapse; width:100%; white-space:nowrap; font-size:13px }
th,td { padding:12px; text-align:left; border-bottom:1px solid #e7ebf0; vertical-align:top }
th { background:#edf1f6; color:#40516a } tr:last-child td { border-bottom:0 }
a { color:#215ca0; text-decoration:none } a:hover { text-decoration:underline }
section { background:white; border:1px solid #dce2e9; border-radius:10px;
 margin:16px 0; padding:20px }
pre { white-space:pre-wrap; overflow-wrap:anywhere; background:#f5f7fa; padding:14px;
 border-radius:6px; font:12px/1.6 ui-monospace,monospace; max-height:450px; overflow:auto }
.grid { display:grid; grid-template-columns:1fr 1fr; gap:20px } .status { font-weight:650 }
@media(max-width:800px) { body {padding:16px} .grid {grid-template-columns:1fr} }
"""


def _text(value: Any) -> str:
    return html.escape("not recorded" if value is None else str(value), quote=True)


def _json(value: Any) -> str:
    return (
        _text(json.dumps(value, indent=2, ensure_ascii=False))
        if value is not None
        else "not recorded"
    )


def write_dashboard(settings: Settings) -> Path:
    snapshot = collect_snapshot(settings)
    parts = [
        "<!doctype html><html lang='en'><head><meta charset='utf-8'>",
        "<meta name='viewport' content='width=device-width,initial-scale=1'>",
        "<meta http-equiv='Content-Security-Policy' content=\"default-src 'none'; "
        "style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'\">",
        "<title>Pilot 0 · Qualification dashboard</title><style>",
        CSS,
        "</style></head><body>",
        "<header><p class='label'>Utilyze · Pilot 0</p><h1>Qualification dashboard</h1>",
        f"<p class='muted'>Saved evidence · {_text(snapshot['generated_at'])} "
        "· Read-only snapshot</p>",
        "</header><div class='bar'>",
    ]
    for status, count in snapshot["counts"].items():
        parts.append(
            f"<div class='card'><span class='label'>{_text(status)}</span>"
            f"<strong>{count}</strong><span>tasks</span></div>"
        )
    rate = snapshot["accepted_rate"]
    parts.append(
        "<div class='card'><span class='label'>Accepted rate</span><strong>"
        + (f"{rate:.1%}" if rate is not None else "—")
        + "</strong><span>accepted / all tasks</span></div>"
    )
    for name, result in snapshot["qualifications"].items():
        parts.append(
            f"<div class='card'><span class='label'>{name}</span>"
            f"<strong>{_text(result['status'])}</strong>"
            f"<span>{_text(result['source'])}</span></div>"
        )
    parts += [
        "</div><p class='muted'>Qualification results use recorded manual outcomes and "
        "fresh-clone audit history. Overlap alone is not a qualification pass. "
        "Saved verdicts are historical; generating this page does not rerun verification.</p>",
        "<h2>Tasks and attempts</h2><div class='scroll'><table><thead><tr>",
    ]
    headers = [
        "Task ID",
        "Attempt",
        "Slot",
        "Status",
        "Saved verdict",
        "Failing checks",
        "Duration s",
        "Wall s",
        "Tokens in / out",
        "Model",
    ]
    parts.extend(f"<th>{h}</th>" for h in headers)
    parts.append("</tr></thead><tbody>")
    for index, row in enumerate(snapshot["runs"]):
        verdict = row["verdict"] or {}
        failed = ", ".join(k for k, v in verdict.get("checks", {}).items() if v["status"] == "fail")
        values = [
            row["attempt"],
            row["slot"],
            row["status"],
            verdict.get("verdict"),
            failed or "—",
            row["duration_s"],
            row["wall_duration_s"],
            f"{row['input_tokens'] if row['input_tokens'] is not None else '—'} / "
            f"{row['output_tokens'] if row['output_tokens'] is not None else '—'}",
            row["model"],
        ]
        parts.append(f"<tr><td><a href='#run-{index}'>{_text(row['task_id'])}</a></td>")
        parts.extend(f"<td>{_text(v)}</td>" for v in values)
        parts.append("</tr>")
    if not snapshot["runs"]:
        parts.append("<tr><td colspan='10'>No tasks recorded</td></tr>")
    parts += ["</tbody></table></div><h2>Task details</h2>"]
    for index, row in enumerate(snapshot["runs"]):
        parts.append(
            f"<section id='run-{index}'><h3>{_text(row['task_id'])} "
            f"· attempt {_text(row['attempt'])}</h3><div class='grid'><div>"
        )
        verdict = row["verdict"] or {}
        parts.append(
            "<h3>Verdict reasons</h3><pre>"
            + _json(verdict.get("reasons") if verdict else None)
            + "</pre>"
        )
        parts.append("<h3>Checks</h3><pre>" + _json(verdict.get("checks")) + "</pre>")
        parts.append(
            "<h3>Attempt and queue evidence</h3><pre>"
            + _json({k: v for k, v in row.items() if k not in ("receipt", "verdict")})
            + "</pre></div><div>"
        )
        parts.append("<h3>Receipt fields</h3><pre>" + _json(row["receipt"]) + "</pre>")
        parts.append(
            "<h3>Changed files</h3><pre>"
            + _json((row["receipt"] or {}).get("changed_files"))
            + "</pre></div></div></section>"
        )
    parts += [
        "<h2>Evidence warnings</h2><pre>",
        _json(snapshot["warnings"]),
        "</pre>",
        "<h2>Qualification source reports</h2>",
    ]
    for report in snapshot["manual_reports"]:
        parts.append(
            f"<section><h3>{_text(report['name'])}</h3><pre>{_text(report['text'])}</pre></section>"
        )
    parts.append("</body></html>")
    return write_output(settings, "dashboard.html", "".join(parts))
