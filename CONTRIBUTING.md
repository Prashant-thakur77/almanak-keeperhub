# Contributing

Bug reports, questions and pull requests are welcome. This code sends real transactions, so changes to the
signing, submitting and exit paths get the closest look.

## Set up

You need Python 3.12 or later and [uv](https://docs.astral.sh/uv/).

```bash
git clone https://github.com/Prashant-thakur77/almanak-keeperhub && cd almanak-keeperhub
uv venv --python 3.12 && source .venv/bin/activate
uv pip install -e ".[dev]"
```

Linux and macOS only: the receipts log uses `fcntl` file locks, which Windows does not have.

## Check your change

```bash
ruff check almanak_keeperhub tests scripts && ruff format --check almanak_keeperhub tests scripts
mypy almanak_keeperhub --ignore-missing-imports
pytest -q
```

None of these needs a KeeperHub key or the network. CI runs the same three.

Two more, when they apply:

- **Dependencies or packaging:** `uv build && scripts/smoke_install.sh dist/*.whl` installs the wheel into an empty
  environment and runs it.
- **Signing, submitting, simulating or exits:** `tests/e2e/rehearsal.sh --testnet` runs a whole strategy lifecycle on
  a local fork against a stand-in for KeeperHub. It needs [Foundry](https://getfoundry.sh) and sends nothing to a
  real network.

`tests/live` talks to the real KeeperHub and sends Base Sepolia transactions. It is skipped unless
`ALMANAK_KEEPERHUB_LIVE=1` is set. Do not set it without meaning to.

## What a change should keep true

- No private key is ever read, stored or logged by this package.
- A retry of the same work carries the same idempotency key. Anything that differs between attempts, such as the
  nonce or gas, stays out of the key.
- When something is unknown (a selector, a dry-run result, a vault address), the code stops. It does not guess.
- A transaction that may have been broadcast is never reported as failed without its hash.

A bug fix comes with a test that fails without it.

## Pull requests

One topic per pull request, with a short description of what changed and how you tested it. Add a line to
`CHANGELOG.md` when users would notice the change.

## Releases

For the maintainer:

1. Set the version in `pyproject.toml` and `almanak_keeperhub/__init__.py`, and date its section in `CHANGELOG.md`.
2. Run `tests/e2e/rehearsal.sh --testnet` on the oldest and the newest supported Almanak.
3. Publish a GitHub release tagged `v<version>`. The `release` workflow builds the package, installs it into an empty
   environment, and publishes it to PyPI.

PyPI has to trust the workflow once, in the project's
[publishing settings](https://pypi.org/manage/project/almanak-keeperhub/settings/publishing/): owner
`Prashant-thakur77`, repository `almanak-keeperhub`, workflow `release.yml`, environment `pypi`.

## Security

Do not open a public issue for a vulnerability. See [SECURITY.md](SECURITY.md#reporting).
