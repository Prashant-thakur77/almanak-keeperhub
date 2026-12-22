"""A send whose answer was lost: nothing new goes out until it is settled, and it never lands twice."""

from __future__ import annotations

import json
import os
import signal
import subprocess
import sys
import threading
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

import httpx
import pytest
import respx
from almanak.framework.execution.interfaces import SubmissionError
from click.testing import CliRunner

from almanak_keeperhub.cli import main
from almanak_keeperhub.client import KeeperHubClient
from almanak_keeperhub.errors import KeeperHubAPIError
from almanak_keeperhub.guarded_exit import GuardedExit, run_guarded_exit
from almanak_keeperhub.receipts import ReceiptLog
from almanak_keeperhub.signer import KeeperHubSigner, work_id_scope
from almanak_keeperhub.submitter import KeeperHubSubmitter
from almanak_keeperhub.unanswered import UnansweredLog, UnansweredWork, may_have_arrived
from tests.unit.test_adapters import BASE, EXEC_URL, ORG_WALLET, TX_HASH, VAULT, completed, deposit_tx, status_body

EXIT_URL = f"{BASE}/api/execute/check-and-execute"


@pytest.fixture
def client() -> KeeperHubClient:
    c = KeeperHubClient(api_key="kh_test", base_url=BASE)
    c.capabilities.raw_calldata = True
    return c


@pytest.fixture
def receipts(tmp_path: Path) -> ReceiptLog:
    return ReceiptLog(tmp_path / "receipts.json")


async def _no_sleep(_: float) -> None:
    return None


def _submitter(client: KeeperHubClient, **kwargs: Any) -> KeeperHubSubmitter:
    async def no_receipt(_: str) -> None:
        return None

    return KeeperHubSubmitter(client=client, receipt_fetcher=no_receipt, sleep=_no_sleep, **kwargs)


async def _signed(client: KeeperHubClient, intent: str) -> Any:
    with work_id_scope(intent):
        return await KeeperHubSigner(client=client, address=ORG_WALLET).sign(deposit_tx(), "base")


def _cli(*args: str) -> Any:
    env = {"KEEPERHUB_API_KEY": "kh_test", "KEEPERHUB_BASE_URL": BASE, "KEEPERHUB_WALLET_ADDRESS": ORG_WALLET}
    # In a thread: the command starts its own event loop, and most callers here already run in one.
    with ThreadPoolExecutor(1) as pool:
        return pool.submit(CliRunner().invoke, main, list(args), env=env).result()


def _age(receipts: ReceiptLog, hours: float) -> None:
    path = UnansweredLog(receipts).path
    entries = json.loads(path.read_text())
    entries[0]["sent_at"] = (datetime.now(UTC) - timedelta(hours=hours)).isoformat()
    path.write_text(json.dumps(entries))


# --- a real process, killed between the request and the answer --------------------


class _KeeperHub(ThreadingHTTPServer):
    """Counts what it carries out. ``hang``: take the request, then never answer it."""

    daemon_threads = True

    def __init__(self) -> None:
        super().__init__(("127.0.0.1", 0), _Handler)
        self.done: dict[str, dict[str, Any]] = {}
        self.hang = True
        self.accept = True
        self.arrived = threading.Event()
        self.release = threading.Event()


class _Handler(BaseHTTPRequestHandler):
    server: _KeeperHub

    def do_POST(self) -> None:  # noqa: N802
        self.rfile.read(int(self.headers["Content-Length"]))
        key = self.headers["Idempotency-Key"]
        replay = key in self.server.done
        if self.server.accept and not replay:
            n = len(self.server.done) + 1
            self.server.done[key] = completed(f"exec-{n}", "0x" + f"{n:064x}")
        self.server.arrived.set()
        if self.server.hang:
            self.server.release.wait(30)
            return
        body = json.dumps(self.server.done[key] | ({"idempotentReplay": True} if replay else {})).encode()
        self.send_response(202)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *_: Any) -> None:
        return None


@pytest.fixture
def keeperhub() -> Iterator[_KeeperHub]:
    server = _KeeperHub()
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    yield server
    server.release.set()
    server.shutdown()
    server.server_close()
    thread.join()


CHILD = """
import asyncio, sys
from almanak_keeperhub.client import KeeperHubClient
from tests.unit.test_unanswered import _signed, _submitter
async def go():
    client = KeeperHubClient(api_key="kh_test", base_url=sys.argv[1])
    client.capabilities.raw_calldata = True
    result = await _submitter(client).submit([await _signed(client, sys.argv[2])])
    print("SENT", result[0].tx_hash)
asyncio.run(go())
"""


def _child(server: _KeeperHub, receipts: ReceiptLog, intent: str) -> subprocess.Popen[str]:
    env = {**os.environ, "ALMANAK_KEEPERHUB_RECEIPTS": str(receipts.path)}
    url = f"http://127.0.0.1:{server.server_address[1]}"
    root = Path(__file__).resolve().parents[2]
    return subprocess.Popen(
        [sys.executable, "-c", CHILD, url, intent],
        cwd=root,
        env=env,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )


@pytest.mark.parametrize("arrived", [True, False], ids=["request-arrived", "request-lost"])
def test_a_killed_process_leads_to_exactly_one_transaction(
    keeperhub: _KeeperHub, receipts: ReceiptLog, arrived: bool
) -> None:
    keeperhub.accept = arrived
    first = _child(keeperhub, receipts, "intent-1")
    assert keeperhub.arrived.wait(60), first.communicate(timeout=5)
    first.send_signal(signal.SIGKILL)
    first.communicate()
    assert not receipts.path.exists() or receipts._read() == []  # the answer never reached the disk
    keeperhub.hang, keeperhub.accept = False, True

    # The restarted strategy decides again: a new intent id, so a key KeeperHub has never seen.
    second = _child(keeperhub, receipts, "intent-2")
    out, err = second.communicate(timeout=60)
    assert "SENT" not in out and "nothing was sent" in err
    assert len(keeperhub.done) == (1 if arrived else 0)

    url = f"http://127.0.0.1:{keeperhub.server_address[1]}"
    result = CliRunner().invoke(
        main, ["recover", "--finish", "--yes"], env={"KEEPERHUB_API_KEY": "kh_test", "KEEPERHUB_BASE_URL": url}
    )
    assert result.exit_code == 0, result.output
    assert ("had arrived the first time" if arrived else "was sent now") in result.output
    assert len(keeperhub.done) == 1
    assert [e["tx_hash"] for e in receipts._read()] == ["0x" + f"{1:064x}"]

    # Settled: the next decision is new work and goes through.
    third = _child(keeperhub, receipts, "intent-3")
    out, err = third.communicate(timeout=60)
    assert "SENT" in out, err
    assert len(keeperhub.done) == 2


# --- which answers settle a send ---------------------------------------------------


@respx.mock
async def test_the_work_is_on_disk_when_the_request_leaves_and_gone_once_it_is_answered(
    client: KeeperHubClient, receipts: ReceiptLog
) -> None:
    seen: list[dict[str, Any]] = []

    def answer(_: httpx.Request) -> httpx.Response:
        seen.extend(UnansweredLog(receipts).entries())
        return httpx.Response(202, json=completed())

    respx.post(EXEC_URL).mock(side_effect=answer)
    signed = await _signed(client, "a")
    await _submitter(client).submit([signed])

    assert [e["key"] for e in seen] == [signed.idempotency_key]
    assert UnansweredLog(receipts).entries() == []


@respx.mock
async def test_giving_up_on_timeouts_blocks_new_work_but_not_a_retry(
    client: KeeperHubClient, receipts: ReceiptLog
) -> None:
    route = respx.post(EXEC_URL).mock(side_effect=httpx.ReadTimeout("slow"))
    with pytest.raises(SubmissionError):
        await _submitter(client, max_in_progress_retries=2).submit([await _signed(client, "a")])
    calls = route.call_count

    with pytest.raises(SubmissionError, match="nothing was sent"):
        await _submitter(client).submit([await _signed(client, "b")])
    assert route.call_count == calls

    route.mock(side_effect=None, return_value=httpx.Response(202, json=completed(idempotentReplay=True)))
    results = await _submitter(client).submit([await _signed(client, "a")])
    assert results[0].submitted is True
    assert UnansweredLog(receipts).entries() == []


@respx.mock
@pytest.mark.parametrize(
    "answer",
    [
        httpx.ConnectError("down"),
        httpx.Response(400, json={"error": "bad args"}),
        httpx.Response(401, json={"error": "bad key"}),
        httpx.Response(429, json={"error": "slow down"}),
        httpx.Response(503, json={"error": "simulator down", "broadcastAttempted": False}),
        httpx.Response(202, json={"executionId": "e", "status": "failed", "error": "cap exceeded"}),
    ],
    ids=["no-connection", "invalid", "auth", "rate-limit", "stopped-before-sending", "refused"],
)
async def test_a_definite_refusal_leaves_nothing_open(
    client: KeeperHubClient, receipts: ReceiptLog, answer: Any
) -> None:
    respx.post(EXEC_URL).mock(side_effect=[answer] * 3)
    try:
        results = await _submitter(client, max_in_progress_retries=1).submit([await _signed(client, "a")])
        assert results[0].submitted is False
    except SubmissionError:
        pass
    assert UnansweredLog(receipts).entries() == []


@respx.mock
async def test_a_refusal_after_a_timeout_does_not_settle_the_first_attempt(
    client: KeeperHubClient, receipts: ReceiptLog
) -> None:
    respx.post(EXEC_URL).mock(side_effect=[httpx.ReadTimeout("slow"), httpx.Response(401, json={"error": "revoked"})])
    with pytest.raises(SubmissionError):
        await _submitter(client).submit([await _signed(client, "a")])
    assert len(UnansweredLog(receipts).entries()) == 1


@respx.mock
async def test_a_failure_after_submission_may_have_begun_stays_open(
    client: KeeperHubClient, receipts: ReceiptLog
) -> None:
    body = {"executionId": "e9", "status": "failed", "error": "no reply from the RPC", "broadcastAttempted": True}
    respx.post(EXEC_URL).mock(return_value=httpx.Response(202, json=body))
    results = await _submitter(client).submit([await _signed(client, "a")])
    assert results[0].submitted is False
    assert UnansweredLog(receipts).entries()[0]["execution_id"] == "e9"


def test_what_may_have_arrived() -> None:
    assert may_have_arrived(httpx.ReadTimeout("x")) is True
    assert may_have_arrived(httpx.ConnectTimeout("x")) is False
    assert may_have_arrived(KeeperHubAPIError("x", status=500)) is True
    assert may_have_arrived(KeeperHubAPIError("x", status=202)) is True  # an answer without an execution id
    assert may_have_arrived(KeeperHubAPIError("x", status=422)) is False
    assert may_have_arrived(KeeperHubAPIError("x", status=409)) is True
    assert may_have_arrived(KeeperHubAPIError("x", status=422, payload={"broadcastAttempted": True})) is True


def test_a_crash_between_the_receipt_and_the_cleanup_is_not_held_against_anyone(receipts: ReceiptLog) -> None:
    log = UnansweredLog(receipts)
    log.open("k", kind="call", work={})
    receipts.record("exec-1", tx_hash=TX_HASH, idempotency_key="k")
    assert log.entries() == []
    assert log.open("other", kind="call", work={}) is False


def test_a_key_keeperhub_has_forgotten_is_not_retried(receipts: ReceiptLog) -> None:
    log = UnansweredLog(receipts)
    log.open("k", kind="call", work={})
    assert log.open("k", kind="call", work={}) is True
    _age(receipts, 23.5)
    with pytest.raises(UnansweredWork):
        log.open("k", kind="call", work={})


# --- exits ------------------------------------------------------------------------


def _exit(work_id: str) -> GuardedExit:
    return GuardedExit(vault=VAULT, chain_id=8453, wallet=ORG_WALLET, shares=5, work_id=work_id)


@respx.mock
async def test_a_partial_exit_without_an_answer_blocks_the_next_one(
    client: KeeperHubClient, receipts: ReceiptLog
) -> None:
    route = respx.post(EXIT_URL).mock(side_effect=httpx.ReadTimeout("slow"))
    with pytest.raises(httpx.ReadTimeout):
        await run_guarded_exit(client, _exit("one"), receipts=receipts)
    with pytest.raises(UnansweredWork, match="redeem of 5 shares"):
        await run_guarded_exit(client, _exit("two"), receipts=receipts)
    assert route.call_count == 1

    # A dry run signs nothing, so it is never held up and leaves nothing behind.
    route.mock(side_effect=None, return_value=httpx.Response(200, json={"executed": True, "simulated": True}))
    await run_guarded_exit(client, _exit("three"), receipts=receipts, simulate=True)
    assert len(UnansweredLog(receipts).entries()) == 1

    met = {"met": False, "observedValue": "0", "targetValue": "5", "operator": "gte"}
    route.mock(return_value=httpx.Response(200, json={"executed": False, "conditionResult": met}))
    result = _cli("recover", "--finish", "--yes")
    assert result.exit_code == 0 and "Nothing was sent" in result.output
    assert UnansweredLog(receipts).entries() == []


def test_an_open_deposit_does_not_block_an_exit(receipts: ReceiptLog) -> None:
    log = UnansweredLog(receipts)
    log.open("deposit", kind="call", work={})
    assert log.open("exit", kind="exit", work={}) is False
    with pytest.raises(UnansweredWork):
        log.open("deposit-2", kind="call", work={})


# --- the command line ---------------------------------------------------------------


async def _leave_open(client: KeeperHubClient) -> None:
    with respx.mock:
        respx.post(EXEC_URL).mock(side_effect=httpx.ReadTimeout("slow"))
        with pytest.raises(SubmissionError):
            await _submitter(client, max_in_progress_retries=0).submit([await _signed(client, "a")])


async def test_run_stops_before_the_strategy_decides(
    client: KeeperHubClient, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    await _leave_open(client)
    monkeypatch.setattr("almanak.cli.almanak.main", lambda **_: pytest.fail("the strategy ran"))
    (tmp_path / "config.json").write_text('{"chain": "base"}')
    result = _cli("run", "-d", str(tmp_path), "--once")
    assert result.exit_code == 1 and "almanak-keeperhub recover" in result.output


async def test_recover_only_looks_unless_told(client: KeeperHubClient, receipts: ReceiptLog) -> None:
    await _leave_open(client)
    with respx.mock:  # any request would fail
        result = _cli("recover")
    assert result.exit_code == 1
    assert "deposit" in result.output and "--finish" in result.output and "--discard" in result.output
    assert len(UnansweredLog(receipts).entries()) == 1


async def test_recover_asks_before_it_may_send_on_a_mainnet(client: KeeperHubClient, receipts: ReceiptLog) -> None:
    await _leave_open(client)
    with respx.mock:
        result = _cli("recover", "--finish")  # no answer to the prompt
    assert result.exit_code == 1 and "on a mainnet" in result.output
    assert len(UnansweredLog(receipts).entries()) == 1


async def test_recover_never_resends_after_the_window(client: KeeperHubClient, receipts: ReceiptLog) -> None:
    await _leave_open(client)
    _age(receipts, 30)
    with respx.mock:
        result = _cli("recover", "--finish", "--yes")
        assert result.exit_code == 1 and "too old" in result.output
        assert _cli("recover", "--discard", "--yes").exit_code == 0
    assert _cli("recover").output.startswith("nothing to recover")


@respx.mock
async def test_recover_reads_a_named_execution_without_sending(client: KeeperHubClient, receipts: ReceiptLog) -> None:
    """KeeperHub accepted the work and named it, but the process died before there was a hash."""
    post = respx.post(EXEC_URL).mock(return_value=httpx.Response(202, json={"executionId": "e1", "status": "running"}))
    status = respx.get(f"{BASE}/api/execute/e1/status").mock(
        return_value=httpx.Response(200, json=status_body("e1", "running", tx_hash=None))
    )
    clock = iter(range(0, 100_000, 1000))
    with pytest.raises(SubmissionError):
        await _submitter(client, now=lambda: float(next(clock))).submit([await _signed(client, "a")])
    assert _cli("recover").exit_code == 1

    status.mock(return_value=httpx.Response(200, json=status_body("e1", "completed")))
    result = _cli("recover")
    assert result.exit_code == 0 and TX_HASH in result.output
    assert post.call_count == 1
    assert receipts.find_by_hash(TX_HASH)["execution_id"] == "e1"


@respx.mock
async def test_a_conflict_is_settled_by_reading_the_original(client: KeeperHubClient, receipts: ReceiptLog) -> None:
    conflict = {"error": "different body", "code": "idempotency_conflict", "originalExecutionId": "e7"}
    respx.post(EXEC_URL).mock(return_value=httpx.Response(409, json=conflict))
    respx.get(f"{BASE}/api/execute/e7/status").mock(
        return_value=httpx.Response(200, json=status_body("e7", "completed"))
    )
    with pytest.raises(SubmissionError, match="e7"):
        await _submitter(client).submit([await _signed(client, "a")])
    assert _cli("recover").exit_code == 0
    assert receipts.find_by_hash(TX_HASH)["recovered"] is True


@respx.mock
async def test_recover_finishes_an_open_exit_and_an_open_deposit_in_one_go(
    client: KeeperHubClient, receipts: ReceiptLog
) -> None:
    await _leave_open(client)
    exit_route = respx.post(EXIT_URL).mock(side_effect=httpx.ReadTimeout("slow"))
    with pytest.raises(httpx.ReadTimeout):
        await run_guarded_exit(client, _exit("one"), receipts=receipts)
    assert len(UnansweredLog(receipts).entries()) == 2

    met = {"met": True, "observedValue": "5", "targetValue": "5", "operator": "gte"}
    done = {"executed": True, "conditionResult": met, "executionId": "e2", "status": "completed"}
    exit_route.mock(
        side_effect=None, return_value=httpx.Response(200, json=done | {"transactionHash": "0x" + "cd" * 32})
    )
    respx.get(f"{BASE}/api/execute/e2/status").mock(
        return_value=httpx.Response(200, json=status_body("e2", "completed", tx_hash="0x" + "cd" * 32))
    )
    respx.post(EXEC_URL).mock(return_value=httpx.Response(202, json=completed()))
    result = _cli("recover", "--finish", "--yes")
    assert result.exit_code == 0, result.output
    assert {e["function"] for e in receipts._read()} == {"redeem", "deposit"}


@respx.mock
async def test_a_hash_that_came_late_is_still_marked_verified(client: KeeperHubClient, receipts: ReceiptLog) -> None:
    respx.post(EXEC_URL).mock(return_value=httpx.Response(202, json={"executionId": "e1", "status": "running"}))
    respx.get(f"{BASE}/api/execute/e1/status").mock(
        return_value=httpx.Response(200, json=status_body("e1", "completed"))
    )
    submitter = _submitter(client)
    await submitter.submit([await _signed(client, "a")])
    await submitter.get_receipt(TX_HASH, timeout=5)
    assert receipts.find_by_hash(TX_HASH)["verified"] is True


def test_recover_refuses_both_choices() -> None:
    assert _cli("recover", "--finish", "--discard").exit_code == 2


def test_two_processes_cannot_both_start(receipts: ReceiptLog) -> None:
    started, refused = [], []

    def begin(n: int) -> None:
        try:
            UnansweredLog(ReceiptLog(receipts.path)).open(f"k{n}", kind="call", work={})
            started.append(n)
        except UnansweredWork:
            refused.append(n)

    threads = [threading.Thread(target=begin, args=(n,)) for n in range(8)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert (len(started), len(refused)) == (1, 7)
