#!/usr/bin/env bash
# ScoutMinion runner.
# - Sanitises NO_PROXY: httpx (OpenMinion's transport) crashes with
#   "Invalid port: ':1]'" when NO_PROXY contains bracketed IPv6 entries
#   such as [::1] — see FINDINGS notes in README.md.
# - Loads .env.local when present (OPENAI_COMPATIBLE_API_KEY).
set -euo pipefail
cd "$(dirname "$0")"
export NO_PROXY="localhost,127.0.0.1,::1,198.19.0.1,198.19.0.2"
export no_proxy="$NO_PROXY"
if [ -f .env.local ]; then set -a; . ./.env.local; set +a; fi
exec .venv/bin/python -m scoutminion.main "$@"
