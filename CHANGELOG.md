# Changelog

All notable changes to `almanak-keeperhub`. Versions follow semver.

## 1.2.0 — 2026-12-22

A lost answer can no longer lead to a second send, and exits work on more chains.

Sending:

- Every write is saved before it is sent. If the process dies or gives up before KeeperHub's answer is saved, `run`
  stops before the strategy decides, and nothing different is sent. Before, the next decision was sent as new work, next
  to the first one. This covers `run`, `ax` and `exit`.
- New command `almanak-keeperhub recover`: shows unanswered work and settles it. `--finish` asks KeeperHub again under
  the first key, `--discard` forgets it. Without an option it sends nothing.

Exits:

- `exit` and `exit-guard` work on every EVM chain Almanak knows, not only Base and Base Sepolia. Every chain except
  Base Sepolia asks first.
- `exit-guard run --stale` asks for more shares than any balance can reach. It asked for one more than the balance, so a
  deposit at the wrong moment could turn the demonstration into a redeem.

Failure demos:

- They ship in the package. The bot's `/demo` and the MCP tool `run_failure_demo` failed after `pip install`.
- New command `almanak-keeperhub demo <name>`, on Base Sepolia by default. The scripts used to default to Base mainnet.
  They moved from `demos/failure_modes/` to `almanak_keeperhub/failure_demos/`.

## 1.1.1 — 2026-12-22

Fixes a fresh install, which crashed, guarded exits that could act on the wrong vault, and a read-only MCP server that
could send transactions.

Install:

- Almanak is capped below 3. A fresh install picked up Almanak 3.x, which removed the modules this package
  builds on (`almanak.gateway.services`, `almanak.core`), and crashed. 3.x is not supported yet.
- `click` and `web3` are declared as dependencies. Both were imported but only arrived through Almanak.
- `almanak-keeperhub mcp` without the `mcp` extra names the install command instead of printing a traceback.

- The free Base Sepolia path works on Almanak 2.29, which refuses a vault that is not a Morpho one. The test vault
  is accepted on Base Sepolia only; every other chain keeps Almanak's refusal.

Guarded exits:

- `exit` and `exit-guard show|deploy` use the vault in the strategy's `config.json`. They ignored it and could fall
  back to a demo vault. The order is `--vault`, `ALMANAK_KEEPERHUB_VAULT`, then `config.json`; with none of them, or
  with a config written for another chain, the command stops.
- `exit` accepts `--vault`.
- `exit-guard run` asks for confirmation on a mainnet, as `exit` already did. `--yes` skips it on both. The Telegram
  bot and the MCP server pass `--yes` after their own confirmation, so an exit they start on a mainnet no longer
  stops at a prompt nobody can answer.
- `exit-guard run` refuses a `--chain` or `--vault` that differs from the one the workflow was deployed for.

MCP server:

- A server started without `--write` no longer runs the failure demos that submit a transaction. Only `revert`, a
  dry run, is open to it. The demos also run on the server's chain; they defaulted to Base mainnet.

Also in this release:

- MCP: `guard_exit`, `guard_stale` and `guard_status`, the workflow guard for agents with the same confirm and
  `--write` split as the bot's `/guard` and `/guard stale`.
- Bot: the `/guard` reply's transaction link shows the hash alone.
- The front page and the console are redesigned, with a dark theme.
- `docs/roadmap.md`: what comes next, in order, and why.

## 1.1.0 — 2026-09-23

The guarded exit as a KeeperHub workflow, and the operator surfaces around it.

- `almanak-keeperhub exit-guard deploy|run|status|show`: the exit decision expressed in KeeperHub's own
  builder. A Manual trigger carries the decision, a `web3/check-token-balance` node reads the wallet's vault
  shares, a Condition compares them with the decision, and a Morpho `vault-redeem` sits behind the true
  branch. `deploy` creates and validates it through the workflows API; `run` triggers it with the decision as
  input, follows the execution, and prints the node trace. `--stale` asks for one share more than the
  position holds, so the Condition stops the run and nothing is broadcast; `--expect-shares N` sends any
  decision. Runs are remembered in `keeperhub-exit-guard.json` next to the strategy.
- Telegram: `/guard` (armed, then `/confirm`) runs that workflow; `/guard stale` runs the stale decision with
  no confirmation, since nothing can move. Replies show the node trace and the steps completed.
- `keeper.run_now` accepts workflow input; the returned status carries `node_statuses` and `progress`.
- Console: the keeper card lists the guarded-exit workflow next to the compounder, with every manual run,
  the shares decided, the shares KeeperHub observed, the verdict and the transaction.
- Proof runner: passes both workflow state files to the console export, and writes shields endpoint badges
  (`docs/badges/`) from the same state the console shows.
- `almanak-keeperhub --version` reports the package version (it said 0.1.0 before); a test keeps it equal to
  `pyproject.toml`.
- The finalist panel deck under `docs/panel/` and the diagrams in `docs/img/`.

Upstream state at this release: KeeperHub PRs #2449 and #2452 merged and live on production; #2450, #2531,
#2532, #2533 and #2534 in review; almanak-co/sdk#3 proposed.

## 1.0.0 — 2026-09-16

The hackathon submission, on PyPI.

- Almanak's `Signer`, `Simulator` and `Submitter` implemented against KeeperHub's direct execution API:
  dry run of the exact compiled calldata, one idempotency key per intent, verified receipts handed back as
  Almanak `TransactionReceipt`s, no private key on the machine.
- The wallet registry plugin (`almanak.wallets`) and the gateway servicer that installs the backend; the
  `almanak.execution_backends` entry point proposed upstream.
- `base_sepolia` as a first-class Almanak chain, so the unmodified demo strategy runs on the free path.
- The guarded exit as `check-and-execute`; the scheduled compounder workflow generated from the strategy
  config; the Telegram operator bot; the MCP server; the execution console and its static export; seven
  failure-mode demos; the benchmark; the proof runner.
