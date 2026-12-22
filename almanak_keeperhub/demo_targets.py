"""Chain-specific targets for the guarded exits, the demos and the benchmark.

``ALMANAK_KEEPERHUB_CHAIN`` selects ``base`` (default, mainnet) or
``base_sepolia`` (the free path). The vault on Base Sepolia is the
``contracts/TestVault.sol`` you deployed; pass it in ``ALMANAK_KEEPERHUB_VAULT``
or let it be read from ``demos/metamorpho_base_sepolia/config.json``.

The demo vaults are for the demos only: a command that acts on a user's strategy passes
its own vault to ``demo_targets``.
"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass
from pathlib import Path

from almanak_keeperhub.testnet import BASE_SEPOLIA_CHAIN_ID, BASE_SEPOLIA_USDC

REPO = Path(__file__).resolve().parents[1]


@dataclass(frozen=True)
class DemoTargets:
    chain: str
    chain_id: int
    usdc: str
    vault: str
    explorer: str
    rpc: str


def _vault_from_config(demo_dir: str) -> str | None:
    try:
        return (
            str(json.loads((REPO / "demos" / demo_dir / "config.json").read_text()).get("vault_address") or "") or None
        )
    except (OSError, ValueError):
        return None


def normalise_chain(name: str) -> str:
    chain = name.strip().lower().replace("-", "_")
    return "base_sepolia" if chain == "basesepolia" else chain


def demo_targets(vault: str | None = None) -> DemoTargets:
    chain = normalise_chain(os.environ.get("ALMANAK_KEEPERHUB_CHAIN", "base"))
    if chain == "base_sepolia":
        vault = vault or os.environ.get("ALMANAK_KEEPERHUB_VAULT") or _vault_from_config("metamorpho_base_sepolia")
        if not vault:
            raise SystemExit("set ALMANAK_KEEPERHUB_VAULT to the TestVault you deployed (scripts/deploy_test_vault.sh)")
        rpc = os.environ.get("ALMANAK_BASE_SEPOLIA_RPC_URL") or "https://sepolia.base.org"
        return DemoTargets(
            "base_sepolia", BASE_SEPOLIA_CHAIN_ID, BASE_SEPOLIA_USDC, vault, "https://sepolia.basescan.org/tx/", rpc
        )
    if chain != "base":
        raise SystemExit(f"ALMANAK_KEEPERHUB_CHAIN={chain!r} is not supported here (base or base_sepolia)")
    vault = (
        vault
        or os.environ.get("ALMANAK_KEEPERHUB_VAULT")
        or _vault_from_config("metamorpho_base_yield")
        or ("0xc1256Ae5FF1cf2719D4937adb3bbCCab2E00A2Ca")
    )
    rpc = os.environ.get("ALMANAK_BASE_RPC_URL") or os.environ.get("RPC_URL_BASE") or "https://mainnet.base.org"
    return DemoTargets(
        "base", 8453, "0x833589fCD6eDb6E08f4c7C32D4f71b54bdA02913", vault, "https://basescan.org/tx/", rpc
    )
