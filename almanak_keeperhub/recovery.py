"""``almanak-keeperhub recover``: settle work that never got an answer (see ``unanswered.py``)."""

from __future__ import annotations

from typing import Any

import click
import httpx
from almanak.framework.execution.interfaces import SubmissionError

from almanak_keeperhub.client import ContractCall, KeeperHubClient
from almanak_keeperhub.errors import KeeperHubError
from almanak_keeperhub.guarded_exit import GuardedExit, run_guarded_exit
from almanak_keeperhub.receipts import ReceiptLog
from almanak_keeperhub.submitter import KeeperHubSubmitter
from almanak_keeperhub.unanswered import EXIT, UnansweredLog, describe, in_retry_window

BASE_SEPOLIA = 84532


async def recover_all(
    client: KeeperHubClient | None, receipts: ReceiptLog, *, finish: bool, discard: bool, yes: bool
) -> bool:
    """Settle every open entry that can be settled. False when one is left."""
    log = UnansweredLog(receipts)
    entries = sorted(log.entries(), key=lambda e: e.get("kind") != EXIT)  # an open exit holds up everything else
    if not entries:
        click.echo("nothing to recover: every send has an answer")
        return True
    settled = [
        await _recover(client, receipts, log, entry, finish=finish, discard=discard, yes=yes) for entry in entries
    ]
    return all(settled)


async def _recover(
    client: KeeperHubClient | None,
    receipts: ReceiptLog,
    log: UnansweredLog,
    entry: dict[str, Any],
    *,
    finish: bool,
    discard: bool,
    yes: bool,
) -> bool:
    click.echo(f"no answer saved for: {describe(entry)}")
    if client is not None and entry.get("execution_id") and await _look_up(client, receipts, log, entry):
        return True
    if discard:
        if not yes and not click.confirm("  did you check KeeperHub's run history, and is it settled there?"):
            return False
        log.close(str(entry["key"]))
        click.echo("  discarded: new work can be sent")
        return True
    if not in_retry_window(entry):
        click.echo(
            "  it is too old to ask again: KeeperHub forgets a key after 24 hours and would do the work a second time.\n"
            "  Check its run history at https://app.keeperhub.com, then run `almanak-keeperhub recover --discard`"
        )
        return False
    if finish and client is not None:
        return await _finish(client, receipts, entry, yes=yes)
    click.echo(
        "  almanak-keeperhub recover --finish    get the first result; if it never arrived, it is sent NOW\n"
        "  almanak-keeperhub recover --discard   forget it, after checking KeeperHub's run history"
    )
    return False


async def _look_up(client: KeeperHubClient, receipts: ReceiptLog, log: UnansweredLog, entry: dict[str, Any]) -> bool:
    """KeeperHub had named the execution, so its outcome can be read without sending anything."""
    execution_id = str(entry["execution_id"])
    try:
        status = await client.execution_status(execution_id)
    except (KeeperHubError, httpx.TransportError) as exc:
        click.echo(f"  could not read execution {execution_id}: {exc}")
        return False
    if status.transaction_hash is None and (not status.terminal or status.raw.get("broadcastAttempted") is True):
        click.echo(f"  execution {execution_id} is '{status.status}' and has no transaction yet; try again later")
        return False
    if status.transaction_hash is not None:
        work = entry["work"]
        is_exit = entry.get("kind") == EXIT
        receipts.record(
            execution_id,
            chain_id=work["chain_id"],
            to=work["vault"] if is_exit else work["contract_address"],
            function="redeem" if is_exit else work["function_name"],
            tx_hash=status.transaction_hash,
            transaction_link=status.transaction_link,
            status=status.status,
            verified=all(r.verified for r in status.receipts) if status.receipts else None,
            idempotency_key=entry["key"],
            recovered=True,
        )
    log.close(str(entry["key"]))
    _report(execution_id, status.status, status.transaction_hash, status.error)
    return True


async def _finish(client: KeeperHubClient, receipts: ReceiptLog, entry: dict[str, Any], *, yes: bool) -> bool:
    work = dict(entry["work"])
    if (
        not yes
        and work.get("chain_id") != BASE_SEPOLIA
        and not click.confirm("  if it never arrived, this sends it now on a mainnet. Go on?")
    ):
        return False
    try:
        if entry.get("kind") == EXIT:
            outcome = await run_guarded_exit(client, GuardedExit(**work), receipts=receipts)
            if not outcome.executed:
                click.echo("  not redeemed: the balance no longer covers it. Nothing was sent")
                return True
            _report(str(outcome.execution_id), str(outcome.status), outcome.transaction_hash, None)
            replayed = outcome.idempotent_replay
        else:
            submitter = KeeperHubSubmitter(client=client, receipt_fetcher=_no_receipt, receipts=receipts)
            envelope = await submitter.finish(ContractCall(**work), str(entry["key"]))
            _report(envelope.execution_id, envelope.status, envelope.transaction_hash, envelope.error)
            replayed = envelope.idempotent_replay
    except (KeeperHubError, SubmissionError, TimeoutError, httpx.TransportError) as exc:
        click.echo(f"  {exc}")
    else:
        click.echo("  it had arrived the first time" if replayed else "  it had not arrived before; it was sent now")
    return not any(e.get("key") == entry["key"] for e in UnansweredLog(receipts).entries())


def _report(execution_id: str, status: str, tx_hash: str | None, error: str | None) -> None:
    click.echo(f"  execution {execution_id}: {status}, tx {tx_hash or 'none'}{f' ({error})' if error else ''}")
    if tx_hash:
        click.echo("  Almanak did not record this transaction: check your position before the next run")


async def _no_receipt(_: str) -> None:
    return None
