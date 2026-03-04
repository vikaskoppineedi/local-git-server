#!/usr/bin/env bash
# setup.sh — one-time setup for the local Git HTTP server
set -euo pipefail

REPO_ROOT="$HOME/git-repos"
EXAMPLE_REPO="my-project.git"
SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
SERVER_SCRIPT="$SCRIPT_DIR/git-server.py"
LOG_FILE="$SCRIPT_DIR/git-server.log"
PORT=9172

# ──────────────────────────────────────────────
# 1. Repository directory + example bare repo
# ──────────────────────────────────────────────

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

# ──────────────────────────────────────────────
# 2. ~/.zprofile — aliases
# ──────────────────────────────────────────────

echo "==> Adding aliases to ~/.zprofile"

ALIAS_BLOCK="
# ── git-server aliases (added by setup.sh) ──────────────────────────────────
alias git-server='python3 $SERVER_SCRIPT'

git-server-help() {
  local IP
  IP=\"\$(python3 -c 'import socket; print(socket.gethostbyname(socket.gethostname()))' 2>/dev/null || echo '<server-ip>')\"
  cat <<EOF

  Git HTTP Server — quick reference
  ══════════════════════════════════════════════════════════════════

  Start the server
    git-server                      # runs in foreground, Ctrl-C to stop

  Clone
    git clone http://\$IP:$PORT/<repo>.git           # from another machine
    git clone http://localhost:$PORT/<repo>.git      # on this machine

  Push
    git remote add work http://\$IP:$PORT/<repo>.git
    git push work master

  Pull
    git remote add work http://\$IP:$PORT/<repo>.git
    git pull work master

  Create a new repo on this server
    git init --bare $REPO_ROOT/<new-repo>.git
    git -C $REPO_ROOT/<new-repo>.git config http.receivepack true
    git -C $REPO_ROOT/<new-repo>.git config http.uploadpack true

  List repos
    ls $REPO_ROOT/

  ══════════════════════════════════════════════════════════════════
EOF
}
# ── end git-server aliases ───────────────────────────────────────────────────
"

ZPROFILE="$HOME/.zprofile"

if grep -qF "git-server aliases (added by setup.sh)" "$ZPROFILE" 2>/dev/null; then
    echo "    (aliases already present in ~/.zprofile, skipping)"
else
    printf '%s\n' "$ALIAS_BLOCK" >> "$ZPROFILE"
    echo "    Added aliases to ~/.zprofile"
fi

# ──────────────────────────────────────────────
# Done
# ──────────────────────────────────────────────

echo ""
echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
echo " Setup complete!"
echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
echo ""
echo "  Reload your shell then:"
echo "    git-server          # start the server"
echo "    git-server-help     # show usage"
echo ""
