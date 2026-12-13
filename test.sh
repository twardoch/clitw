#!/usr/bin/env bash
# this_file: test.sh
# ./test.sh [pytest marker expression] — run from a trusted checkout.
set -euo pipefail
cd "$(dirname "$0")"
if (( $# > 1 )); then echo 'Usage: ./test.sh ["pytest marker expression"]' >&2; exit 2; fi

# Prime dependencies first. Set UV_OFFLINE=1 to require a populated cache throughout.
uv sync --locked --extra gui --group gui-test --group docs
scratch=$(mktemp -d)
trap 'rm -rf "$scratch"' EXIT
export UV_CACHE_DIR UV_PYTHON_INSTALL_DIR PLAYWRIGHT_BROWSERS_PATH
UV_CACHE_DIR=$(uv cache dir)
UV_PYTHON_INSTALL_DIR=$(uv python dir)
case "$OSTYPE" in
  darwin*) PLAYWRIGHT_BROWSERS_PATH=${PLAYWRIGHT_BROWSERS_PATH:-"$HOME/Library/Caches/ms-playwright"} ;;
  msys*) scratch=$(cygpath -m "$scratch"); PLAYWRIGHT_BROWSERS_PATH=${PLAYWRIGHT_BROWSERS_PATH:-"$LOCALAPPDATA/ms-playwright"} ;;
  *) PLAYWRIGHT_BROWSERS_PATH=${PLAYWRIGHT_BROWSERS_PATH:-"${XDG_CACHE_HOME:-$HOME/.cache}/ms-playwright"} ;;
esac
for key in ${!CLITW_@} ${!CLITWY_@}; do
  if [[ $key != CLITWY_TEST_CHROMIUM ]]; then unset "$key"; fi
done
export HOME="$scratch" USERPROFILE="$scratch" APPDATA="$scratch" LOCALAPPDATA="$scratch"
export UV_TOOL_DIR="$scratch/tools" UV_TOOL_BIN_DIR="$scratch/bin"
# The Chrome-only probe reads a preinstalled OpenCLI runtime in an isolated prefix.
if [[ ${1:-} == chrome ]]; then
  if [[ -z ${npm_config_prefix:-} ]]; then
    echo 'Set npm_config_prefix to an isolated prefix with the pinned OpenCLI installation' >&2
    exit 2
  fi
else
  export npm_config_prefix="$scratch/npm"
fi
export PYTHON_KEYRING_BACKEND=keyring.backends.null.Keyring
unset XDG_CONFIG_HOME XDG_DATA_HOME XDG_CACHE_HOME XDG_BIN_HOME XDG_STATE_HOME PYTHONPATH

if (( $# )); then
  uv run --no-sync pytest -q -m "$1"
  exit
fi
export UV_OFFLINE=1
# Many legacy tests launch POSIX shell fixtures. Exercise portable contracts on Windows.
tests=(tests)
if [[ $OSTYPE == msys* ]]; then
  tests=(tests/test_contracts.py tests/test_distribution.py tests/test_pins.py tests/test_opencli_fixtures.py)
fi
uv run --no-sync pytest -q "${tests[@]}"
uv build --out-dir "$scratch/dist"
uv run --no-sync python scripts/audit_wheel.py "$scratch"/dist/*.whl

export UV_PROJECT_ENVIRONMENT="$scratch/wheel"
uv sync --locked --no-install-project --no-dev --extra gui
uv pip install --python "$UV_PROJECT_ENVIRONMENT" --no-deps "$scratch"/dist/*.whl
uv pip check --python "$UV_PROJECT_ENVIRONMENT"
uv run --no-sync python -I scripts/check_examples.py
