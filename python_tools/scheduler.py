"""Governance audit runner and cross-OS schedule template generator (cron, launchd, systemd, schtasks)."""

from __future__ import annotations

import datetime as _dt
import json
from pathlib import Path
from typing import Any, Dict, Optional

from .ledger import LedgerStore
from .search_index import analyze_policy_anomalies


def run_governance_audit(
    store: LedgerStore,
    out_json_path: Optional[str | Path] = None,
) -> Dict[str, Any]:
    """Verifies all three cryptographic hash chains and executes the 7-category anomaly scan."""
    chains = store.verify_all()
    ret_map = store.get_retention_map()
    anomalies = analyze_policy_anomalies(store.ledger, store.queue, ret_map)
    report = {
        "schemaVersion": "9.1.0.1",
        "auditedAt": _dt.datetime.now(_dt.timezone.utc).isoformat(),
        "ledgerCount": len(store.ledger),
        "queueCount": len(store.queue),
        "retentionEvents": len(store.retention),
        "chainsOk": chains["ok"],
        "chains": chains,
        "anomalies": anomalies,
    }
    if out_json_path is not None:
        out = Path(out_json_path)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return report


def generate_schedule_template(
    kind: str,
    repo_dir: str | Path,
    ledger_path: str | Path,
    *,
    report_path: str = "efnai-audit-report.json",
) -> str:
    """Emits a ready-to-install daily governance audit schedule for cron, launchd, systemd, or schtasks."""
    k = kind.lower().strip()
    repo = str(Path(repo_dir))
    ledger = str(Path(ledger_path))

    if k == "cron":
        return (
            "# EFNAI V9.1.0.1 — Daily 02:15 governance verification & anomaly audit\n"
            f'15 2 * * * cd "{repo}" && /usr/bin/env python3 -m python_tools verify --ledger "{ledger}" --report "{report_path}"\n'
        )
    if k == "launchd":
        return f"""<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>Label</key>
  <string>org.efnai.indexengine.audit</string>
  <key>WorkingDirectory</key>
  <string>{repo}</string>
  <key>ProgramArguments</key>
  <array>
    <string>/usr/bin/env</string>
    <string>python3</string>
    <string>-m</string>
    <string>python_tools</string>
    <string>verify</string>
    <string>--ledger</string>
    <string>{ledger}</string>
    <string>--report</string>
    <string>{report_path}</string>
  </array>
  <key>StartCalendarInterval</key>
  <dict>
    <key>Hour</key>
    <integer>2</integer>
    <key>Minute</key>
    <integer>15</integer>
  </dict>
</dict>
</plist>
"""
    if k == "systemd":
        return (
            "# Save as ~/.config/systemd/user/efnai-audit.service + efnai-audit.timer\n"
            "[Unit]\nDescription=EFNAI V9.1.0.1 Daily Ledger & Governance Audit\n\n"
            f"[Service]\nType=oneshot\nWorkingDirectory={repo}\n"
            f"ExecStart=/usr/bin/env python3 -m python_tools verify --ledger {ledger} --report {report_path}\n\n"
            "# --- efnai-audit.timer ---\n"
            "[Timer]\nOnCalendar=*-*-* 02:15:00\nPersistent=true\n\n[Install]\nWantedBy=timers.target\n"
        )
    if k == "schtasks":
        return (
            f'schtasks /Create /TN "EFNAI_V9_DailyAudit" /SC DAILY /ST 02:15 '
            f'/TR "python -m python_tools verify --ledger \\"{ledger}\\" --report \\"{report_path}\\"" /F\n'
        )
    raise ValueError(f"Unsupported schedule kind: {kind}. Choose from cron, launchd, systemd, schtasks.")
