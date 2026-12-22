"""Seven failures caused on purpose, through the same signer, simulator and submitter a real run uses.

Each module is a script. ``almanak-keeperhub demo <name>``, the Telegram bot and the MCP server
start them through ``run_demo``, from any strategy directory.
"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

DEMOS = {
    "revert": "revert_caught_by_dry_run",
    "cap": "cap_refused",
    "duplicate": "duplicate_blocked_by_idempotency",
    "crash": "crash_and_resume",
    "selector": "unknown_selector_refused",
    "rpc": "rpc_outage",
    "stale": "stale_exit_not_executed",
}
DRY_RUN_ONLY = frozenset({"revert"})  # the others submit something


def demo_dir(strategy_dir: Path) -> Path:
    """Where a demo runs and logs. Its executions must not end up in the strategy's own receipts."""
    checkout = strategy_dir.resolve().parent / "failure_modes"
    return checkout if checkout.is_dir() else strategy_dir.resolve() / "failure_modes"


def verdicts_path(strategy_dir: Path) -> Path:
    """The verdicts: the published ``docs/receipts.json`` in a checkout, else a file next to the demo's log."""
    configured = os.environ.get("ALMANAK_KEEPERHUB_DEMO_RECEIPTS")
    if configured:
        return Path(configured)
    folder = demo_dir(strategy_dir)
    if folder.parent == strategy_dir.resolve():
        return folder / "verdicts.json"
    return folder.parents[1] / "docs" / "receipts.json"


def run_demo(name: str, *, chain: str, strategy_dir: Path, capture: bool = True) -> tuple[str, int]:
    folder = demo_dir(strategy_dir)
    folder.mkdir(parents=True, exist_ok=True)
    env = os.environ | {
        "ALMANAK_KEEPERHUB_CHAIN": chain,
        "ALMANAK_KEEPERHUB_DEMO_RECEIPTS": str(verdicts_path(strategy_dir).resolve()),
    }
    proc = subprocess.run(  # noqa: S603 - our own module, fixed argv
        [sys.executable, "-m", f"almanak_keeperhub.failure_demos.{DEMOS[name]}"],
        capture_output=capture,
        text=True,
        cwd=folder,
        env=env,
        check=False,
        timeout=900,
    )
    return ((proc.stdout or "") + (proc.stderr or ""), proc.returncode)
