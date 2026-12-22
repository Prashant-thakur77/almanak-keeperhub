"""The failure demos start from an installed package, in any strategy directory."""

from __future__ import annotations

import json
import subprocess
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from threading import Thread
from typing import Any

import pytest
from click.testing import CliRunner

from almanak_keeperhub import failure_demos
from almanak_keeperhub.cli import main
from almanak_keeperhub.failure_demos import DEMOS, demo_dir, run_demo, verdicts_path
from tests.unit.test_mcp_server import make_tools

WALLET = "0x" + "e7" * 20


class _Api(BaseHTTPRequestHandler):
    """KeeperHub and the RPC in one: a wallet, a nonce, and a dry run that would revert."""

    def _reply(self, body: dict[str, Any], status: int = 200) -> None:
        data = json.dumps(body).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self) -> None:  # noqa: N802
        self._reply({"walletAddress": WALLET})

    def do_POST(self) -> None:  # noqa: N802
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        if "jsonrpc" in body:
            self._reply({"jsonrpc": "2.0", "id": body["id"], "result": "0x0"})
        elif body.get("simulate") is True:
            self._reply({"success": False, "wouldRevert": True, "revertReason": "exceeds balance"}, 400)
        else:
            self._reply({"error": "this demo must not submit"}, 500)

    def log_message(self, *_: Any) -> None:
        return None


@pytest.fixture
def api(monkeypatch: pytest.MonkeyPatch):
    server = HTTPServer(("127.0.0.1", 0), _Api)
    Thread(target=server.serve_forever, daemon=True).start()
    url = f"http://127.0.0.1:{server.server_address[1]}"
    monkeypatch.setenv("KEEPERHUB_API_KEY", "kh_test")
    monkeypatch.setenv("KEEPERHUB_BASE_URL", url)
    monkeypatch.setenv("ALMANAK_BASE_SEPOLIA_RPC_URL", url)
    monkeypatch.delenv("ALMANAK_KEEPERHUB_DEMO_RECEIPTS", raising=False)
    monkeypatch.delenv("ALMANAK_KEEPERHUB_VAULT", raising=False)
    monkeypatch.delenv("ALMANAK_KEEPERHUB_RECEIPTS", raising=False)
    yield url
    server.shutdown()
    server.server_close()


def test_a_demo_runs_from_a_directory_outside_the_repository(api: str, tmp_path: Path) -> None:
    output, code = run_demo("revert", chain="base_sepolia", strategy_dir=tmp_path)
    assert code == 0, output
    verdict = json.loads((tmp_path / "failure_modes" / "verdicts.json").read_text())[0]
    assert verdict["broadcast"] is False and "exceeds balance" in verdict["revert_reason"]
    assert (tmp_path / "failure_modes" / "keeperhub-receipts.json").exists()
    assert not (tmp_path / "keeperhub-receipts.json").exists()  # the strategy's own log stays clean
    assert make_tools(tmp_path).failure_modes() == [verdict]


def test_a_checkout_keeps_its_published_places(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("ALMANAK_KEEPERHUB_DEMO_RECEIPTS", raising=False)
    strategy = tmp_path / "demos" / "metamorpho_base_sepolia"
    (tmp_path / "demos" / "failure_modes").mkdir(parents=True)
    strategy.mkdir()
    assert demo_dir(strategy) == tmp_path / "demos" / "failure_modes"
    assert verdicts_path(strategy) == tmp_path / "docs" / "receipts.json"


def test_every_demo_ships_in_the_package() -> None:
    folder = Path(failure_demos.__file__).parent
    assert {f"{module}.py" for module in DEMOS.values()} <= {p.name for p in folder.glob("*.py")}


def test_the_command_is_on_the_testnet_unless_told_and_asks_before_a_mainnet(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    ran: list[tuple[str, str]] = []

    def fake_run(argv: list[str], **kwargs: Any) -> subprocess.CompletedProcess[str]:
        ran.append((argv[2].rpartition(".")[2], kwargs["env"]["ALMANAK_KEEPERHUB_CHAIN"]))
        return subprocess.CompletedProcess(argv, 0, "", "")

    monkeypatch.setenv("KEEPERHUB_API_KEY", "kh_test")
    monkeypatch.setattr(subprocess, "run", fake_run)
    where = ["-d", str(tmp_path)]
    assert CliRunner().invoke(main, ["demo", "duplicate", *where]).exit_code == 0
    assert ran == [("duplicate_blocked_by_idempotency", "base_sepolia")]
    assert CliRunner().invoke(main, ["demo", "duplicate", "--chain", "base", *where]).exit_code == 1
    assert len(ran) == 1
    assert CliRunner().invoke(main, ["demo", "duplicate", "--chain", "base", "--yes", *where]).exit_code == 0
    assert ran[-1][1] == "base"
