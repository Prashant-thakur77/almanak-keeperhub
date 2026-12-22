# almanak-keeperhub

**🏆 1st place of 139 teams, KeeperHub Agent Economy Hackathon (September 2026)**

[![ci](https://github.com/Prashant-thakur77/almanak-keeperhub/actions/workflows/ci.yml/badge.svg)](https://github.com/Prashant-thakur77/almanak-keeperhub/actions/workflows/ci.yml)
[![PyPI](https://img.shields.io/pypi/v/almanak-keeperhub?label=PyPI)](https://pypi.org/project/almanak-keeperhub/)
[![Python](https://img.shields.io/pypi/pyversions/almanak-keeperhub)](https://pypi.org/project/almanak-keeperhub/)
[![license](https://img.shields.io/github/license/Prashant-thakur77/almanak-keeperhub)](https://github.com/Prashant-thakur77/almanak-keeperhub/blob/main/LICENSE)

Run Almanak DeFi strategies through KeeperHub, with no private key on your machine.

- **Checked first:** each strategy transaction is dry-run before it is sent.
- **No double sends:** a retry within 24 hours reuses the same key, so finished work is not sent again.
- **Survives crashes:** work is saved before it is sent. If the answer is lost, nothing new goes out until you settle it.
- **Tested:** 624 unit and property tests, including one that kills a real process in the middle of a send.

Building it also led to 7 merged pull requests in KeeperHub.

> Works with Almanak 2.x (2.28 or later). Almanak 3.x is not supported yet.

## What it does

[Almanak](https://github.com/almanak-co/sdk) is a Python framework for DeFi strategies. A strategy decides what to do,
and Almanak turns that into transactions. Normally the machine running it also holds the private key and sends them.

[KeeperHub](https://keeperhub.com) is a hosted service that signs and sends transactions from a wallet your
organization controls. The key stays in a secure enclave, and spending caps apply to it.

This package connects the two. You run the same strategy with a different command, and KeeperHub does the dry run,
the signing and the sending. The machine holds a KeeperHub API key, which you can revoke, and no wallet key.

## Install

```bash
pip install almanak-keeperhub
```

You need Python 3.12 or later, on Linux or macOS. Add the MCP server with `pip install 'almanak-keeperhub[mcp]'`.

## Quick start

This runs a demo strategy on the Base Sepolia testnet. It deposits 5 test USDC into a test vault and takes them out
again. It costs nothing: the USDC comes from a faucet, and KeeperHub has sponsored the gas there.

1. Create a [KeeperHub](https://app.keeperhub.com) account and an organization API key with the `mcp:write` scope
   (Settings > API keys).
2. Get the demo strategy and check your setup. `doctor` prints your organization wallet's address.

   ```bash
   git clone --depth 1 https://github.com/Prashant-thakur77/almanak-keeperhub
   cd almanak-keeperhub/demos/metamorpho_base_sepolia
   export KEEPERHUB_API_KEY=kh_...
   export ALMANAK_BASE_SEPOLIA_RPC_URL=https://sepolia.base.org
   almanak-keeperhub doctor --chain base_sepolia
   ```

   See the safety check work first. This asks for a deposit far above your balance, and sends nothing:

   ```bash
   almanak-keeperhub demo revert
   ```

3. Send that address some Base Sepolia USDC from [Circle's faucet](https://faucet.circle.com).
4. Run it, one step at a time:

   ```bash
   almanak-keeperhub run --once --fresh --simulate-only   # KeeperHub dry-runs it, nothing is sent
   almanak-keeperhub run --once --fresh                   # approve and deposit 5 test USDC
   almanak-keeperhub exit                                 # redeem the position
   ```

Each run prints its KeeperHub execution ids and transaction hashes. `almanak-keeperhub verify <hash> --chain
base_sepolia` asks KeeperHub for its verdict and shows which wallet acted.

If a run says `HOLD: Insufficient USDC: $0.00` while the wallet has USDC, Almanak could not get a USDC price. Its free
price source limits requests: wait a minute, or set `COINGECKO_API_KEY`.

**Your own strategy:** run the same commands in its directory. The chain is read from its `config.json`, and
`run` accepts every `almanak strat run` option. Start with `--simulate-only`.

**No account yet?** `tests/e2e/rehearsal.sh --testnet` runs the whole lifecycle on a local fork against a stand-in for
KeeperHub. It needs [Foundry](https://getfoundry.sh) and a development install.

## How it works

```text
Almanak strategy  ->  almanak-keeperhub  ->  KeeperHub  ->  chain
decides what to do    dry run, retry key,    signs in its enclave,
                      receipts               sends, verifies
```

1. **Dry run.** KeeperHub simulates the transactions in order. If one would revert, or the dry run itself fails, the
   run stops and nothing is signed.
2. **Send.** The package derives one key from the work itself: chain, sender, target, calldata, value and Almanak's
   intent id. It leaves out the nonce and gas, because those change between attempts. If KeeperHub has seen the key,
   it returns the first result instead of sending again.
3. **Receipt.** The package waits for KeeperHub's verified receipt and gives it to Almanak in Almanak's own format, so
   position tracking keeps working.

Every execution is written to `keeperhub-receipts.json` in the strategy's directory. The work itself is saved before it
is sent, so a crash at any point leaves a trace: the next run picks up the same execution, or stops and asks you to run
`almanak-keeperhub recover`.

There is more around that core:

| Command | What it is for |
|---|---|
| `almanak-keeperhub recover` | Settle a send whose answer was lost in a crash or a timeout, without doing it twice |
| `almanak-keeperhub demo` | Cause one of seven failures on purpose and see how it is handled |
| `almanak-keeperhub exit` | Redeem a vault position. KeeperHub re-reads the balance right before it acts and refuses an outdated decision |
| `almanak-keeperhub exit-guard` | The same check as a KeeperHub workflow |
| `almanak-keeperhub keeper` | A scheduled KeeperHub workflow that deposits idle balances, with no Almanak process running |
| `almanak-keeperhub mcp` | The strategy as tools for an AI agent. It cannot run a real tick or exit unless you pass `--write` |
| `almanak-keeperhub bot` | A Telegram bot that answers only its owner |
| `almanak-keeperhub console` | A local web page with every execution and its verdict |

[Usage](https://github.com/Prashant-thakur77/almanak-keeperhub/blob/main/docs/usage.md) covers each of them.
[Security model](https://github.com/Prashant-thakur77/almanak-keeperhub/blob/main/SECURITY.md) says who can do what,
and what a stolen API key can and cannot do.

## Limits

- **Almanak 3.x does not work.** It removed the interfaces this package uses. The package pins `almanak<3`.
- **No mainnet run yet.** Every recorded run through the hosted KeeperHub was on Base Sepolia. Start small.
- **Retry protection lasts 24 hours**, the time KeeperHub remembers a key. A send that is still unanswered after that has
  to be checked by hand in KeeperHub's run history.
- **A lost answer needs you.** The package stops instead of guessing, so an unattended bot waits until someone runs
  `recover`. Two directories that use one wallet do not see each other's unanswered sends.
- **A bundle is not atomic.** Its transactions are sent one by one, each after the last is confirmed, so an approve
  can land and the deposit after it fail.
- **Exits are checked differently.** `exit` and `exit-guard` compare your balance at the moment of sending instead of
  doing a dry run first. `exit --simulate` gives you the dry run. Only Base and
  Base Sepolia have been tried in a full run.
- **KeeperHub's limits apply**, such as 100 USD per stablecoin transfer. If KeeperHub is down, nothing is sent.
- **Almanak's Safe mode is not supported**, and neither is Windows.
- **Some receipts have no event logs.** If your RPC cannot return a receipt in time, the package uses KeeperHub's
  verified one, and Almanak records the position from the plan instead of from the chain.

## Evidence

Results, transaction links, the benchmark and the seven failure demos are in
[docs/proof.md](https://github.com/Prashant-thakur77/almanak-keeperhub/blob/main/docs/proof.md). The
[console](https://prashant-thakur77.github.io/almanak-keeperhub/console/) lists every recorded execution, and there is
a [demo video](https://youtu.be/wdZJTSivzRI).

## Maintenance and how Codex would help

I maintain this project alone: code, reviews, releases, docs and issues. Adoption is still early, but the stakes are not
small. This code moves real money, it sits between two projects that change often, and nobody else reviews my changes.

It matters beyond this repository because the usual way to run a trading bot is to leave a private key on a server. This
package removes the key and keeps the strategy unchanged. What I needed for it and KeeperHub lacked, I built there: 7
merged pull requests that every KeeperHub user has now.

Where Codex would help, with the work that is waiting:

| Work | Why it matters | What Codex would do |
|---|---|---|
| [Almanak 3.x](https://github.com/Prashant-thakur77/almanak-keeperhub/issues/8) | New Almanak users start on 3.x, which removed the interfaces this package uses | Compare the two versions, plan the port and write its tests |
| Failure cases | [One lost answer](https://github.com/Prashant-thakur77/almanak-keeperhub/issues/7) could move money twice, and 590 passing tests had missed it | Look for the next one: read each path that sends, and write the test that breaks it |
| Reviews | There is no second reviewer for code that signs transactions | Review every pull request before I merge it |
| Upstream changes | Almanak 3.0 broke a fresh install of this package | Read new Almanak and KeeperHub releases, and draft the fix before users hit it |
| [Windows](https://github.com/Prashant-thakur77/almanak-keeperhub/issues/13) and new contributors | Outside help needs quick answers | Triage issues, reproduce reports and prepare small fixes |

The [roadmap](https://github.com/Prashant-thakur77/almanak-keeperhub/blob/main/docs/roadmap.md) has the order, and the
[changelog](https://github.com/Prashant-thakur77/almanak-keeperhub/blob/main/CHANGELOG.md) has what changed. To help,
read [CONTRIBUTING.md](https://github.com/Prashant-thakur77/almanak-keeperhub/blob/main/CONTRIBUTING.md).

## License

MIT. `demos/metamorpho_base_yield/` is Almanak's demo strategy, Apache-2.0, copyright Almanak.
