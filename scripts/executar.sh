#!/usr/bin/env bash
# Roda o NÓRIA direto desta pasta (para quem está desenvolvendo).
# Cria um ambiente .venv local na primeira vez.
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.."
if [ ! -x .venv/bin/python ]; then
  python3 -m venv .venv
  .venv/bin/python -m pip install --upgrade --quiet pip
  .venv/bin/python -m pip install --quiet -r requirements.txt
fi
exec .venv/bin/python -m noria "$@"
