#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
chmod +x "${SCRIPT_DIR}/statlab-app"

echo "Installing StatLab desktop integration..."
"${SCRIPT_DIR}/statlab-app" install

echo
echo "Done! Launch StatLab from your application menu or run:"
echo "  statlab"
echo "  statlab tests"
