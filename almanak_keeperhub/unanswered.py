"""Work that was sent to KeeperHub and never got a definite answer.

A process can die, or lose its connection, after KeeperHub has the request and before the
execution id is on disk. The next decision of the strategy carries a new intent id and so a
new idempotency key, and KeeperHub would carry it out as new work next to the first one.

So every write is saved here *before* it is sent and removed once KeeperHub's answer is saved.
While an entry is left, different work is refused: only a person, or a retry under the same
key, can settle it (``almanak-keeperhub recover``). KeeperHub has no lookup by key, which is
why the package stops instead of settling it alone: asking again under the first key returns
the first result if the request had arrived, but carries out the old decision if it had not.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import httpx

from almanak_keeperhub.errors import KeeperHubAPIError, KeeperHubError, KeeperHubIdempotencyInProgress
from almanak_keeperhub.receipts import ReceiptLog

CALL = "call"
EXIT = "exit"
# KeeperHub remembers a key for 24 hours and then carries it out again. Stop an hour short of that.
RETRY_WINDOW = timedelta(hours=23)


class UnansweredWork(KeeperHubError):
    """Earlier work may or may not have gone through, so nothing new is sent."""

    def __init__(self, entry: dict[str, Any]) -> None:
        super().__init__(
            f"nothing was sent: {describe(entry)} was sent earlier and KeeperHub's answer was never saved, so it may "
            "or may not have gone through. If another run is still sending, wait for it. Otherwise run "
            "`almanak-keeperhub recover` in the strategy's directory"
        )
        self.entry = entry


def describe(entry: dict[str, Any]) -> str:
    work = entry.get("work") or {}
    if entry.get("kind") == EXIT:
        what = f"redeem of {work.get('shares')} shares -> {work.get('vault')}"
    else:
        name = work.get("function_name") or str(work.get("data") or "0x")[:10]
        what = f"{name} -> {work.get('contract_address')}"
    return f"{what} on chain {work.get('chain_id')} ({entry.get('sent_at')})"


def may_have_arrived(exc: Exception) -> bool:
    """Whether KeeperHub could be carrying out a request that ended in this error."""
    if isinstance(exc, httpx.ConnectError | httpx.ConnectTimeout | httpx.PoolTimeout):
        return False  # no connection, so no request
    if isinstance(exc, KeeperHubAPIError):
        attempted = exc.payload.get("broadcastAttempted")
        if isinstance(attempted, bool):
            return attempted
        if exc.status == 409 or isinstance(exc, KeeperHubIdempotencyInProgress):
            return True  # the key is already in use: an earlier request arrived
        return not 400 <= exc.status < 500
    return True


def in_retry_window(entry: dict[str, Any]) -> bool:
    try:
        sent_at = datetime.fromisoformat(str(entry.get("sent_at")))
    except ValueError:
        return False
    return datetime.now(UTC) - sent_at < RETRY_WINDOW


class UnansweredLog:
    """The entries, in a file next to the receipts log. Reads and writes hold a file lock."""

    def __init__(self, receipts: ReceiptLog) -> None:
        self._receipts = receipts
        self._store = ReceiptLog(receipts.path.with_name(f"{receipts.path.stem}-unanswered.json"))

    @property
    def path(self) -> Path:
        return self._store.path

    def entries(self) -> list[dict[str, Any]]:
        return self._still_open(self._store._read()) if self.path.exists() else []

    def open(self, key: str, *, kind: str, work: dict[str, Any]) -> bool:
        """Save work that is about to be sent. True when an earlier attempt under this key is still open.

        Raises ``UnansweredWork`` when different work is open. An exit is only held up by another
        exit: KeeperHub re-reads the balance before a redeem, and a lost deposit must not keep
        someone from leaving a position.
        """
        known = False

        def apply(entries: list[dict[str, Any]]) -> list[dict[str, Any]]:
            nonlocal known
            entries = self._still_open(entries)
            for entry in entries:
                if entry.get("key") == key and in_retry_window(entry):
                    known = True
                elif kind == CALL or entry.get("kind") == EXIT:
                    raise UnansweredWork(entry)
            if known:
                return entries
            return entries + [{"key": key, "kind": kind, "sent_at": datetime.now(UTC).isoformat(), "work": work}]

        self._store._mutate(apply)
        return known

    def note_execution(self, key: str, execution_id: str) -> None:
        """KeeperHub named the execution but not its outcome: enough to ask for it later without resending."""

        def apply(entries: list[dict[str, Any]]) -> list[dict[str, Any]]:
            for entry in entries:
                if entry.get("key") == key:
                    entry["execution_id"] = execution_id
            return entries

        self._store._mutate(apply)

    def close(self, key: str) -> None:
        self._store._mutate(lambda entries: [e for e in entries if e.get("key") != key])

    def _still_open(self, entries: list[dict[str, Any]]) -> list[dict[str, Any]]:
        """Drop entries whose receipt is on disk: the process died between saving it and closing the entry."""
        if not entries:
            return []
        answered = [
            (r.get("idempotency_key"), str(r.get("recorded_at", "")))
            for r in self._receipts._read()
            if r.get("idempotency_key")
        ]
        return [
            e for e in entries if not any(k == e.get("key") and at >= str(e.get("sent_at", "")) for k, at in answered)
        ]
