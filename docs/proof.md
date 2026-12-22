# Evidence

What was run through the hosted KeeperHub, when, and where to check it. All of it is on **Base Sepolia**, from the
organization wallet
[`0xe7Db…6Ac9`](https://sepolia.basescan.org/address/0xe7DbACbDD4Cb2ddfF5681dCD9E56Fcf488E36Ac9), between 12 and 23
September 2026. Nothing here was run on a mainnet.

Check any row yourself with `almanak-keeperhub verify <hash or execution id> --chain base_sepolia`, or look it up in
the [console](https://prashant-thakur77.github.io/almanak-keeperhub/console/).

## Totals

From [`state.json`](console/console-data/state.json), as of 23 September 2026: 549 executions, all 549 verified by
KeeperHub, 0 failed. Most come from the benchmark below and from a workflow that ran a full deposit and exit every six
hours that month. That workflow is now [started by hand](../.github/workflows/proof.yml).

## Benchmark

Run on 15 September 2026 by [`scripts/benchmark.py`](../scripts/benchmark.py). Full output with every hash:
[`benchmark.md`](benchmark.md).

| Measure | Result |
|---|---|
| Impossible deposits refused before sending | 50 of 50 |
| Valid dry runs | 50 of 50 |
| Real approvals landed and verified | 200 of 200 |
| Time from sending to verified receipt | median 7.82 s, 95th percentile 11.99 s |
| Dry run time | median 1.18 s, 95th percentile 1.73 s |
| Retries of finished work | 50 of 50 returned the first result, 0 sent twice |
| Processes killed right after sending, once the answer was recorded | 10 of 10 settled by a new process, 0 sent again |

## Transactions

| What | Link | Execution |
|---|---|---|
| Strategy run: approve | [0x29dd40a6…5203c8](https://sepolia.basescan.org/tx/0x29dd40a6db7016bf0b75f49ef56da3b64b44e81e25e473cc6d19c7930a5203c8) | `az13hw7qn9y9dhs52s4rg` |
| Same run: deposit of 5 USDC | [0x70b453be…5a7a87](https://sepolia.basescan.org/tx/0x70b453be43f4b8c4d40837baa7bd6f16fa3cc909038a590978b831b6605a7a87) | `au5z8vtzv8s9xm811z93j` |
| Redeem | [0x91777e39…17f0a4](https://sepolia.basescan.org/tx/0x91777e39d4fc1748f632a4e73d16e2b6475781097d9682011583635fde17f0a4) | `7rshlqcgwoxkia3iz052b` |
| Guarded exit, run by the GitHub workflow | [0xdf51810b…41f7d4](https://sepolia.basescan.org/tx/0xdf51810ba2851e7c4c29863e4945c41787ce8e8f0e21bca39694bf9f0541f7d4) | `8q6azz7iy224ef6jh8x5w` |
| Keeper workflow, run by KeeperHub's engine | [0x3e31e8c1…68cf16](https://sepolia.basescan.org/tx/0x3e31e8c1d0d66242f11929417e3aa3dc58677f6b5c205e5ae0c23b0caa68cf16) | workflow `7cloybpqfrjvjv756dd2r` |
| Exit workflow: an outdated decision, stopped | none, nothing was sent | `qez8b9fhipm7c4zcqa6sg` |
| Exit workflow: a current decision, redeemed | [0xc18e3c7f…2479d](https://sepolia.basescan.org/tx/0xc18e3c7fb2c9be914115d835e29042bc6593b5408e8c0f77ac64965d3282479d) | `90eswt00kn44cw2szpl80` |
| The same work sent twice, one transaction | [0x965fa66a…e30c2a](https://sepolia.basescan.org/tx/0x965fa66afab02671772d282258c65df27cb7d10cb2b314d15ff949e0b6e30c2a) | `0w8daipzivbp8merzysca` |

The explorer shows KeeperHub's relayer as the sender, because KeeperHub sponsored the gas. The events name the
organization wallet.

The results of the seven [failure demos](usage.md#failure-demos) are in [`receipts.json`](receipts.json). Three Claude
sessions over the MCP server are in [`agent-session.md`](agent-session.md).

## Tests

| Layer | What it checks | Count |
|---|---|---|
| Unit | API shapes, decoding, retry keys, crash recovery, exits, packaging, the bot, the console and the MCP server. One kills a real process in the middle of a send and counts the transactions | 220 |
| Property | All 339 known function signatures decode without loss under random arguments; bad calldata is refused; a key depends on the work and not on the attempt | 404 |
| Live | The documented API behaviour, against the real KeeperHub. Sends testnet transactions, so it only runs when asked. Last run 23 September 2026: [11 passed](conformance.json) | 11 |
| Fresh install | The built wheel in an empty environment, on the oldest and newest supported Almanak | 2 |
| Rehearsal | A full lifecycle on a local fork against a stand-in for KeeperHub, by hand before a release | 2 |

The rehearsal shows the parts fit together. It is not evidence of a run through KeeperHub.

## Merged into KeeperHub

| Change | Issue | Pull request | Merged |
|---|---|---|---|
| Accept raw calldata on `contract-call` | [#2426](https://github.com/KeeperHub/keeperhub/issues/2426) | [#2449](https://github.com/KeeperHub/keeperhub/pull/2449) | 15 Sep 2026 |
| Simulate a sequence of calls, each on the state the last one left | [#2427](https://github.com/KeeperHub/keeperhub/issues/2427) | [#2452](https://github.com/KeeperHub/keeperhub/pull/2452) | 15 Sep 2026 |
| Return the acting wallet on sponsored executions | [#2428](https://github.com/KeeperHub/keeperhub/issues/2428) | [#2450](https://github.com/KeeperHub/keeperhub/pull/2450) | 28 Sep 2026 |
| Aggregate mixed magnitudes without truncating fractions | [#2496](https://github.com/KeeperHub/keeperhub/issues/2496) | [#2534](https://github.com/KeeperHub/keeperhub/pull/2534) | 1 Oct 2026 |
| Warn on an approve with no allowance check before it | [#2367](https://github.com/KeeperHub/keeperhub/issues/2367) | [#2533](https://github.com/KeeperHub/keeperhub/pull/2533) | 2 Oct 2026 |
| EVM chain runbook, and a seed that fails on a chain with no explorer | [#2497](https://github.com/KeeperHub/keeperhub/issues/2497) | [#2532](https://github.com/KeeperHub/keeperhub/pull/2532) | 7 Oct 2026 |
| Workflow preflight simulates each write on the state before it | [#2519](https://github.com/KeeperHub/keeperhub/issues/2519) | [#2531](https://github.com/KeeperHub/keeperhub/pull/2531) | 8 Oct 2026 |

This package uses the first two: raw calldata, and dry runs of a whole bundle.

A proposal to Almanak for pluggable execution backends,
[almanak-co/sdk#3](https://github.com/almanak-co/sdk/issues/3), was closed as not planned in November 2026: the 2.x line
takes no more changes.

## More

[Demo video](https://youtu.be/wdZJTSivzRI) · [Hackathon deck, September 2026](panel/deck.pdf) ·
[API notes, checked against production](api-notes-verified.md) · [Feedback to KeeperHub](keeperhub-feedback.md) ·
[Feedback to Almanak](almanak-feedback.md)
