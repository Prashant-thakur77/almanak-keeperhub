#!/usr/bin/env bash
# Install the package the way a new user would, into an empty environment, and run it.
#
#   scripts/smoke_install.sh dist/*.whl               # a built wheel
#   scripts/smoke_install.sh almanak-keeperhub        # what PyPI serves today
#   scripts/smoke_install.sh dist/*.whl almanak==2.28.0   # extra requirements are passed to pip
#
# Needs no KeeperHub key and sends nothing. PYTHON picks the interpreter (default: python3).
set -euo pipefail
[ $# -ge 1 ] || { echo "usage: $0 <wheel or requirement> [more requirements]"; exit 2; }

WORK="$(mktemp -d)"
trap 'rm -rf "$WORK"' EXIT
unset KEEPERHUB_API_KEY KEEPERHUB_WALLET_ADDRESS ALMANAK_KEEPERHUB_VAULT PYTHONPATH

"${PYTHON:-python3}" -m venv "$WORK/venv"
"$WORK/venv/bin/pip" install --quiet --disable-pip-version-check "$@"
"$WORK/venv/bin/pip" check
CLI="$WORK/venv/bin/almanak-keeperhub"
cd "$WORK"   # away from the checkout, so only the installed package can be imported

expect() {  # expect <exit code> <text in the output> <command...>
  local want="$1" text="$2" code=0 out
  shift 2
  out="$("$@" 2>&1)" || code=$?
  if [ "$code" != "$want" ] || ! grep -qF -- "$text" <<<"$out"; then
    echo "FAILED: ${*/#$WORK\/venv\/bin\//} (exit $code, wanted $want and \"$text\")"
    echo "$out" | tail -20
    exit 1
  fi
  echo "ok: ${*/#$WORK\/venv\/bin\//}"
}

expect 0 "version" "$CLI" --version
expect 0 "exit-guard" "$CLI" --help
for command in run ax exit demo verify console bot mcp doctor; do
  expect 0 "Usage:" "$CLI" "$command" --help
done
expect 1 "KEEPERHUB_API_KEY  : MISSING" "$CLI" doctor --chain base_sepolia
expect 1 "almanak-keeperhub[mcp]" "$CLI" mcp
expect 0 "backend installed" "$WORK/venv/bin/python" -c \
  "from almanak_keeperhub import gateway; gateway.install(); print('backend installed')"
expect 0 "7 demos" env KEEPERHUB_API_KEY=unused "$WORK/venv/bin/python" -c "import importlib
from almanak_keeperhub.failure_demos import DEMOS
for name in DEMOS.values(): importlib.import_module(f'almanak_keeperhub.failure_demos.{name}')
print(len(DEMOS), 'demos')"
"$WORK/venv/bin/pip" list 2>/dev/null | grep -E "^almanak"
