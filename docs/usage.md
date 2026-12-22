# Usage

Everything beyond the [quick start](../README.md#quick-start). Commands read the strategy directory you are in, or the
one given with `-d`. Each has `--help`.

- [Settings](#settings) · [Running a strategy](#running-a-strategy) · [Exits](#exits) ·
  [The keeper](#the-keeper-scheduled-deposits) · [MCP server](#mcp-server) · [Telegram bot](#telegram-bot) ·
  [Console](#console) · [Checking a transaction](#checking-a-transaction) ·
  [Failure demos](#failure-demos) · [Your own test vault](#your-own-test-vault) · [Code map](#code-map)

## Settings

Set these in the environment. [`.env.example`](../.env.example) has all of them with comments. Only the first is
required.

| Variable | What it does |
|---|---|
| `KEEPERHUB_API_KEY` | Organization API key. `mcp:write` can send; `mcp:read` can only dry-run |
| `ALMANAK_<CHAIN>_RPC_URL` | RPC for reads, such as `ALMANAK_BASE_RPC_URL`. Public RPCs limit requests, so your own is more reliable |
| `KEEPERHUB_WALLET_ADDRESS` | Skips looking up the organization wallet. A wrong address is refused |
| `ALMANAK_KEEPERHUB_VAULT` | Vault for `exit` and `exit-guard`, in place of the one in `config.json` |
| `ALMANAK_KEEPERHUB_RECEIPTS` | Where to keep the receipts file |
| `ALMANAK_KEEPERHUB_IDEMPOTENCY_SALT` | Changes every retry key. Only for repeating identical work on purpose within 24 hours |

## Running a strategy

`almanak-keeperhub run` takes every `almanak strat run` option and adds one.

```bash
almanak-keeperhub run --once --dry-run          # Almanak plans; KeeperHub is not asked
almanak-keeperhub run --once --simulate-only    # KeeperHub dry-runs the exact transactions; nothing is sent
almanak-keeperhub run --once                    # for real
```

`--simulate-only` uses a throwaway state store, so it does not change what the strategy remembers. If you exited a
position outside Almanak, for example with `almanak-keeperhub exit`, add `--fresh` to the next run. Otherwise the
strategy still believes it holds the position.

A private key in `ALMANAK_PRIVATE_KEY` or `PRIVATE_KEY` is dropped before the run starts.

Almanak's agent CLI works the same way:

```bash
almanak-keeperhub ax --chain base swap USDC WETH 1 --dry-run
```

## After a crash

If the process dies or loses its connection right after a send, nobody knows whether KeeperHub got the request. The
package saved the work before sending it, so the next `run` stops and says so instead of sending something new.

```bash
almanak-keeperhub recover             # shows what is open, and settles what KeeperHub can answer; sends nothing
almanak-keeperhub recover --finish    # asks again under the first key
almanak-keeperhub recover --discard   # forgets it, after you checked KeeperHub's run history
```

`--finish` never does the work twice. If KeeperHub had the request, it returns the first result. If the request was
lost, KeeperHub does the work now, so use it only if you still want that decision carried out. It asks first on a
mainnet, and stops working after 23 hours, because KeeperHub forgets a key after 24.

Almanak has no record of a transaction settled this way. Check your position, and start the next run with `--fresh` if
it changed.

## Exits

A decision to exit can be out of date by the time it is carried out: something else already redeemed, or a deposit
landed. Both exits have KeeperHub read the balance right before the redeem and refuse if it no longer covers the
decision.

They take the chain from `config.json` or `--chain`, and work on any EVM chain that both Almanak and KeeperHub support.
Every chain except Base Sepolia asks before it redeems. The balance is read from `ALMANAK_<CHAIN>_RPC_URL`, or from the
chain's public RPC. Only Base and Base Sepolia have been tried in a full run, so start with `exit --simulate`.

```bash
almanak-keeperhub exit --simulate       # check and dry run, nothing signed
almanak-keeperhub exit                  # redeem everything held
almanak-keeperhub exit --expect-shares 5000000
```

The vault is `--vault`, then `ALMANAK_KEEPERHUB_VAULT`, then `vault_address` in `config.json`. With none of them, the
command stops. On a mainnet it asks before it redeems; `--yes` skips the question.

`exit-guard` is the same decision as a KeeperHub workflow, which you can open and read in KeeperHub's builder:

```bash
almanak-keeperhub exit-guard deploy     # creates and validates the workflow; nothing runs yet
almanak-keeperhub exit-guard run        # sends the decision; a Condition node checks it before the redeem
almanak-keeperhub exit-guard run --stale    # a decision no position can cover, to see it refused
almanak-keeperhub exit-guard status
```

The demo directory remembers the maintainer's workflow, which your key cannot run. Deploy your own first.

## The keeper: scheduled deposits

A KeeperHub workflow that deposits idle balances on a schedule, with no Almanak process running. It is generated from
the vault, token and chain in `config.json`.

```bash
almanak-keeperhub keeper show       # print the workflow
almanak-keeperhub keeper deploy     # create it, switched off
almanak-keeperhub keeper enable     # start the schedule; --off stops it
almanak-keeperhub keeper run        # run it once now
almanak-keeperhub keeper status
```

It only moves balances between `--min` and `--max` (1 and 90 by default) and leaves larger ones to the strategy.

## MCP server

`almanak-keeperhub mcp` gives an AI agent the strategy as tools. It needs `pip install 'almanak-keeperhub[mcp]'`.

```json
{ "mcpServers": { "almanak-keeperhub": {
    "command": "almanak-keeperhub",
    "args": ["mcp", "-d", "/path/to/strategy", "--chain", "base_sepolia"],
    "env": { "KEEPERHUB_API_KEY": "kh_...", "ALMANAK_BASE_SEPOLIA_RPC_URL": "https://sepolia.base.org" } } } }
```

| Tool | What it does | Needs `--write` |
|---|---|---|
| `status`, `list_executions`, `list_dry_runs`, `keeper`, `guard_status` | Read the recorded state | no |
| `failure_modes` | Read the verdicts of the failure demos | no |
| `benchmark` | Read the recorded benchmark, from a checkout of this repository | no |
| `verify` | KeeperHub's verdict on a hash or execution id, and who acted | no |
| `simulate_tick` | Dry-run one strategy tick | no |
| `guard_stale` | Trigger the exit workflow with a decision it should refuse | no |
| `run_failure_demo` | Run a [failure demo](#failure-demos), from a checkout. `revert` is open to everyone; the rest submit a transaction | all but `revert` |
| `run_tick`, `exit_position`, `guard_exit` | Send for real. Each also needs `confirm=true` | yes |

For an agent that should only look, use a `mcp:read` key as well. Then KeeperHub refuses a send too.

## Telegram bot

```bash
export ALMANAK_KEEPERHUB_TELEGRAM_BOT_TOKEN=...   # from @BotFather
almanak-keeperhub bot
```

The first start prints a secret. Send `/start <secret>` to the bot to become its owner; every other chat is refused.
It then prints the chat id to save as `ALMANAK_KEEPERHUB_TELEGRAM_CHAT_ID`.

Reading: `/status`, `/executions`, `/dryruns`, `/keeper`, `/verify <hash>`, `/simulate`. Sending: `/tick`, `/exit` and
`/guard`, each followed by `/confirm` within 60 seconds. `/guard stale` sends a decision the workflow should refuse.
`/demo <name>` runs a failure demo and needs a checkout; all of them except `revert` submit a transaction.

With both variables set, `run` also sends one message for each transaction, settlement and refusal.

## Console

```bash
almanak-keeperhub console            # http://127.0.0.1:8642; --no-open for a machine without a browser
almanak-keeperhub console --export site
```

A local page listing every execution and dry run. Inspect asks KeeperHub for its verdict on a row. `--export` writes
the same thing as a static site.

## Checking a transaction

```bash
almanak-keeperhub verify <transaction hash or execution id> --chain base_sepolia
```

When KeeperHub sponsors the gas, a block explorer shows KeeperHub's relayer as the sender. `verify` decodes the events
to show that your organization wallet was the one acting.

`almanak-keeperhub doctor` checks the key, wallet, balances, chain and spending caps. `api-features` asks KeeperHub
which optional API features it has.

## Failure demos

Seven demos cause a failure on purpose and show what happens. They use the same code as a real run, and work from any
directory. They run on Base Sepolia unless you pass `--chain base`, which asks first.

```bash
almanak-keeperhub demo revert
```

| Demo | Failure | Expected result |
|---|---|---|
| `revert` | A deposit far above the balance | The dry run refuses it. The only demo that never submits anything |
| `duplicate` | The same work sent twice | One transaction; the second answer is a replay |
| `crash` | The process dies right after sending | A new process settles it without sending again |
| `cap` | A 150 USDC transfer | KeeperHub's 100 USD cap refuses it |
| `rpc` | The local RPC is down | It still lands, through KeeperHub's own RPC |
| `selector` | Calldata nobody can decode | Refused, never guessed |
| `stale` | An exit larger than the position | KeeperHub checks first and refuses |

Their log and verdicts go to `failure_modes/` in the strategy's directory, apart from the strategy's own receipts. The
code is in [`almanak_keeperhub/failure_demos/`](../almanak_keeperhub/failure_demos).

## Your own test vault

The demo config points at a test vault that is already deployed on Base Sepolia and has no owner. To use your own:

```bash
scripts/deploy_test_vault.sh --rpc https://sepolia.base.org --private-key 0x...   # a throwaway key with faucet ETH
python scripts/testnet_config.py 0x<vault>
```

Almanak has no testnet of its own. This package registers `base_sepolia` (chain id 84532) with Almanak, so nothing
compiled for it can carry the mainnet's chain id. It also lets Almanak accept a plain ERC-4626 vault there. Every other
chain keeps Almanak's own vault check.

## Code map

| File | Role |
|---|---|
| `gateway.py` | Swaps KeeperHub's three parts into Almanak's gateway |
| `simulator.py`, `signer.py`, `submitter.py` | The dry run; the retry key; sending and settling |
| `client.py`, `errors.py` | KeeperHub's REST API and its errors |
| `calldata.py` | Turns calldata back into a function call, or refuses |
| `receipts.py` | The receipts file, which is also how a crashed run resumes |
| `wallets.py`, `testnet.py` | The organization wallet and Base Sepolia, as Almanak sees them |
| `guarded_exit.py`, `exit_workflow.py`, `keeper.py` | The two exits and the scheduled workflow |
| `cli.py`, `bot.py`, `mcp_server.py`, `console/`, `notify.py`, `verify.py` | What you use |

The retry key is `sha256(v2 | chain id | from | to | data | value | intent id)`, plus the salt if you set one.
