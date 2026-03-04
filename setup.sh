#!/usr/bin/env bash
# setup.sh — one-time setup for the local Git HTTP server
set -euo pipefail

REPO_ROOT="$HOME/git-repos"
EXAMPLE_REPO="my-project.git"
SERVER_SCRIPT="$(cd "$(dirname "$0")" && pwd)/git-server.py"

echo "==> Creating repository root: $REPO_ROOT"
mkdir -p "$REPO_ROOT"

echo "==> Initialising bare repository: $REPO_ROOT/$EXAMPLE_REPO"
if [ -d "$REPO_ROOT/$EXAMPLE_REPO" ]; then
    echo "    (already exists, skipping)"
else
    git init --bare "$REPO_ROOT/$EXAMPLE_REPO"
fi

echo "==> Enabling push (http.receivepack) and pull (http.uploadpack)"
git -C "$REPO_ROOT/$EXAMPLE_REPO" config http.receivepack true
git -C "$REPO_ROOT/$EXAMPLE_REPO" config http.uploadpack true

echo "==> Making git-server.py executable"
chmod +x "$SERVER_SCRIPT"

echo ""
echo "Setup complete!"
echo ""
echo "Start the server:"
echo "    python3 $SERVER_SCRIPT"
echo ""
echo "Then on any machine:"
echo "    git remote add work http://<server-ip>:9172/$EXAMPLE_REPO"
echo "    git push work master   # or: git pull work master"
