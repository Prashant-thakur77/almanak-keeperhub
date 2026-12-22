"""Chain id, RPC and explorer for an exit, on any EVM chain Almanak knows.

Whether KeeperHub can act on a chain is KeeperHub's answer to give: it refuses a chain it does
not support before anything is signed.
"""

from __future__ import annotations

import os
from dataclasses import dataclass

from almanak_keeperhub.demo_targets import normalise_chain


@dataclass(frozen=True)
class ExitTargets:
    chain: str
    chain_id: int
    vault: str
    rpc: str
    explorer: str


def exit_targets(chain_name: str, vault: str) -> ExitTargets:
    """Raises ``ValueError`` for a chain without an id, an RPC or EVM accounts. The vault is the caller's."""
    from almanak.core.chains import ChainRegistry

    from almanak_keeperhub.testnet import register_testnets

    register_testnets()
    descriptor = ChainRegistry.try_resolve(normalise_chain(chain_name))
    if descriptor is None:
        raise ValueError(f"{chain_name!r} is not a chain Almanak knows")
    if descriptor.family.value != "EVM":
        raise ValueError(f"exits need an EVM chain; {descriptor.name} is not one")
    name = str(descriptor.name)
    rpc = os.environ.get(f"ALMANAK_{name.upper()}_RPC_URL")
    if not rpc and name == "base":
        rpc = os.environ.get("RPC_URL_BASE")
    rpc = rpc or descriptor.rpc.public_rpc
    if not rpc:
        raise ValueError(f"no public RPC known for {name}; set ALMANAK_{name.upper()}_RPC_URL")
    browse_url = descriptor.explorer.browse_url if descriptor.explorer else None
    explorer = f"{browse_url.rstrip('/')}/tx/" if browse_url else ""
    return ExitTargets(name, int(descriptor.chain_id), vault, rpc, explorer)
