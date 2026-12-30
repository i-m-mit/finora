#!/bin/bash
set -e
export NEXT_TELEMETRY_DISABLED=1
if ! node -e 'process.exit(+process.versions.node.split(".")[0] === 24 ? 0 : 1)' 2>/dev/null; then
  export NVM_DIR="${NVM_DIR:-$HOME/.nvm}"
  if [[ ! -s "$NVM_DIR/nvm.sh" ]]; then echo "Install Node 24 or NVM first." >&2; exit 1; fi
  source "$NVM_DIR/nvm.sh" --no-use
  nvm use --silent 24
fi
cd frontend
exec "$@"
