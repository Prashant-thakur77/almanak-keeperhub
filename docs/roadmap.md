# Roadmap

What comes next, in order, and why. Each item lands as its own change with tests and a line in
[CHANGELOG.md](../CHANGELOG.md). There are no dates: one person maintains this.

## Where it stands (December 2026)

Almanak 2.x strategies run through KeeperHub with a dry run, one idempotency key per piece of work, and verified
receipts back in Almanak's own parsers. Around that sit the CLI, a Telegram bot, a console, an MCP server and two
KeeperHub workflows. All recorded runs through the hosted KeeperHub were on Base Sepolia. Nothing has been run
through it on a mainnet yet.

## Next

| Item | Why | What it takes |
|---|---|---|
| Almanak 3.x | 3.x removed the interfaces this package is built on, and new Almanak users start there. | 3.x plugins may only sign. KeeperHub has no endpoint that signs a general EVM transaction and returns it unsent, so this starts with a request to KeeperHub. |
| A mainnet run | The code path is the same, but nobody should have to take that on trust. | A funded organization wallet, one deposit and exit with a small amount on Base, and the receipts published. |
| Exits on every chain KeeperHub supports | `exit` and `exit-guard` know Base and Base Sepolia only. | Take the chain id, RPC and explorer from Almanak's chain registry instead of a fixed table. |
| Failure demos in the package | `/demo` on the bot and `run_failure_demo` over MCP only work from a checkout. | Move the demos into the package, or say plainly that they are missing. |

## Later

| Item | Why |
|---|---|
| Windows | The receipts log uses `fcntl` locks. |
| Pause on anomalies | Several refusals in a row, or a receipt that does not match, should stop the compounder and say so. |
| `verify --all` | One command that re-checks every recorded execution and names any mismatch. |
| Almanak behind a Safe with Zodiac Roles | Teams that run Almanak this way cannot use this package today. |

## Not planned

- A hosted service. The package runs where the strategy runs; KeeperHub is the hosted part.
- Selling execution per call.
- Rewriting strategy logic as KeeperHub nodes beyond what the strategy's config declares.
