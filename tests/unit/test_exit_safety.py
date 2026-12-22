"""Which vault an exit redeems from, and what has to be confirmed before it does."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from click.testing import CliRunner

from almanak_keeperhub import cli, guarded_exit, keeper
from almanak_keeperhub.client import ConditionResult, GuardedOutcome, KeeperHubClient

MINE = "0x" + "11" * 20
OTHER = "0x" + "22" * 20
WALLET = "0x" + "e7" * 20


@pytest.fixture(autouse=True)
def _env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("KEEPERHUB_API_KEY", "kh_test")
    monkeypatch.setenv("KEEPERHUB_WALLET_ADDRESS", WALLET)
    for name in ("ALMANAK_KEEPERHUB_VAULT", "ALMANAK_KEEPERHUB_EXIT_GUARD_STATE", "ALMANAK_KEEPERHUB_EXIT_ID"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("ALMANAK_KEEPERHUB_CHAIN", "base")  # the commands set it; restore it afterwards


def _config(directory: Path, *, chain: str = "base", vault: str | None = MINE) -> None:
    config = {"chain": chain}
    if vault:
        config["vault_address"] = vault
    (directory / "config.json").write_text(json.dumps(config))


def _shown_vault(args: list[str]) -> str:
    result = CliRunner().invoke(cli.main, ["exit-guard", "show", *args])
    assert result.exit_code == 0, result.output
    redeem = json.loads(result.output)["nodes"][3]["data"]["config"]
    return redeem["contractAddress"]


def test_the_vault_comes_from_the_strategy_config(tmp_path: Path) -> None:
    _config(tmp_path)
    assert _shown_vault(["-d", str(tmp_path)]) == MINE


def test_the_option_beats_the_environment_which_beats_the_config(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _config(tmp_path)
    monkeypatch.setenv("ALMANAK_KEEPERHUB_VAULT", OTHER)
    assert _shown_vault(["-d", str(tmp_path)]) == OTHER
    assert _shown_vault(["-d", str(tmp_path), "--vault", MINE]) == MINE


@pytest.mark.parametrize("vault", [None, "0x1234"])
def test_a_missing_or_malformed_vault_is_an_error_never_a_default(tmp_path: Path, vault: str | None) -> None:
    _config(tmp_path, vault=vault)
    for args in (["exit-guard", "show"], ["exit", "--simulate"]):
        result = CliRunner().invoke(cli.main, [*args, "-d", str(tmp_path)])
        assert result.exit_code == 1
        assert "--vault" in result.output


def test_a_vault_configured_for_another_chain_is_not_used(tmp_path: Path) -> None:
    _config(tmp_path, chain="base")
    result = CliRunner().invoke(cli.main, ["exit-guard", "show", "-d", str(tmp_path), "--chain", "base_sepolia"])
    assert result.exit_code == 1
    assert "base_sepolia" in result.output and "--vault" in result.output


@pytest.fixture
def redeemed(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """Vaults that `exit` asked KeeperHub to redeem from."""
    vaults: list[str] = []

    async def shares(rpc: str, vault: str, owner: str) -> int:
        return 5

    async def wallet(self: KeeperHubClient) -> str:
        return WALLET

    async def run(client, exit_, *, simulate=False, receipts=None):  # noqa: ANN001, ANN202
        vaults.append(exit_.vault)
        return GuardedOutcome(
            executed=True,
            condition=ConditionResult(met=True, observed_value="5", target_value="5", operator="gte"),
            execution_id="e1",
            status="completed",
            transaction_hash="0x" + "ab" * 32,
            idempotent_replay=False,
            raw={},
        )

    monkeypatch.setattr(guarded_exit, "current_shares", shares)
    monkeypatch.setattr(guarded_exit, "run_guarded_exit", run)
    monkeypatch.setattr(KeeperHubClient, "wallet_address", wallet)
    return vaults


def test_exit_redeems_from_the_configured_vault_once_confirmed(tmp_path: Path, redeemed: list[str]) -> None:
    _config(tmp_path)
    args = ["exit", "-d", str(tmp_path)]
    declined = CliRunner().invoke(cli.main, args, input="n\n")
    assert declined.exit_code == 2 and redeemed == []
    assert CliRunner().invoke(cli.main, args, input="y\n").exit_code == 0
    assert CliRunner().invoke(cli.main, [*args, "--yes"]).exit_code == 0
    assert redeemed == [MINE, MINE]


@pytest.fixture
def triggered(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """Share counts sent to a workflow deployed on Base mainnet."""
    sent: list[str] = []
    (tmp_path / "keeperhub-exit-guard.json").write_text(
        json.dumps({"workflow_id": "wf1", "vault": MINE, "wallet": WALLET, "chain": "base"})
    )

    async def shares(rpc: str, vault: str, owner: str) -> int:
        return 5

    async def run_now(client, workflow_id, *, input=None, **kwargs):  # noqa: ANN001, ANN202
        sent.append(input["shares"])
        return {
            "execution_id": "x1",
            "status": "completed",
            "transaction_hashes": [],
            "node_statuses": [{"nodeId": "gate", "status": "completed"}],
            "progress": {"totalSteps": 4, "completedSteps": 3},
            "error": None,
        }

    monkeypatch.setattr(guarded_exit, "current_shares", shares)
    monkeypatch.setattr(keeper, "run_now", run_now)
    return sent


def test_exit_guard_run_confirms_on_a_mainnet(tmp_path: Path, triggered: list[str]) -> None:
    args = ["exit-guard", "run", "-d", str(tmp_path)]
    declined = CliRunner().invoke(cli.main, args, input="n\n")
    assert declined.exit_code == 2 and triggered == []
    assert CliRunner().invoke(cli.main, [*args, "--yes"]).exit_code == 0
    assert triggered == ["5"]


@pytest.mark.parametrize("extra", [["--chain", "base_sepolia"], ["--vault", OTHER]])
def test_exit_guard_run_refuses_a_target_the_workflow_was_not_deployed_for(
    tmp_path: Path, triggered: list[str], extra: list[str]
) -> None:
    result = CliRunner().invoke(cli.main, ["exit-guard", "run", "-d", str(tmp_path), "--yes", *extra])
    assert result.exit_code == 1 and triggered == []
    assert "deploy" in result.output
