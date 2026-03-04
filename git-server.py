#!/usr/bin/env python3
"""
Simple Git HTTP Server
Serves git repositories over HTTP using git-http-backend (CGI).
Supports push and pull from any device on the local network.
"""

import os
import subprocess
import logging
from http.server import HTTPServer, BaseHTTPRequestHandler
from pathlib import Path

# ──────────────────────────────────────────────
# Configuration — edit these if needed
# ──────────────────────────────────────────────

PORT = 9172
HOST = "0.0.0.0"  # Listen on all interfaces so other machines can reach us

# Directory that holds bare repositories (e.g. ~/git-repos/my-project.git)
REPO_ROOT = Path.home() / "git-repos"

# Path to git-http-backend. Detection order:
#   1. Explicit value below (set to "" to auto-detect)
#   2. $(git --exec-path)/git-http-backend   (works on macOS + Linux)
#   3. /opt/homebrew search                  (Homebrew fallback)
#   4. /usr/lib/git-core/git-http-backend    (Debian/Ubuntu fallback)
GIT_HTTP_BACKEND = ""  # Leave empty for auto-detect

# ──────────────────────────────────────────────
# Logging
# ──────────────────────────────────────────────

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s  %(levelname)-7s  %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
log = logging.getLogger("git-server")


def find_git_http_backend() -> str:
    """Return the absolute path to git-http-backend, or raise RuntimeError."""

    # 1. Explicit config value
    if GIT_HTTP_BACKEND:
        if os.path.isfile(GIT_HTTP_BACKEND) and os.access(GIT_HTTP_BACKEND, os.X_OK):
            return GIT_HTTP_BACKEND
        raise RuntimeError(f"GIT_HTTP_BACKEND is set to '{GIT_HTTP_BACKEND}' but that file is not executable.")

    # 2. git --exec-path  (most reliable — works wherever git is installed)
    try:
        exec_path = subprocess.check_output(
            ["git", "--exec-path"], stderr=subprocess.DEVNULL
        ).decode().strip()
        candidate = os.path.join(exec_path, "git-http-backend")
        if os.path.isfile(candidate) and os.access(candidate, os.X_OK):
            log.debug("Found git-http-backend via git --exec-path: %s", candidate)
            return candidate
    except (subprocess.CalledProcessError, FileNotFoundError):
        pass

    # 3. Homebrew on Apple Silicon / Intel
    try:
        result = subprocess.run(
            ["find", "/opt/homebrew", "-name", "git-http-backend"],
            capture_output=True, text=True, timeout=5,
        )
        for line in result.stdout.splitlines():
            line = line.strip()
            if line and os.access(line, os.X_OK):
                log.debug("Found git-http-backend via Homebrew: %s", line)
                return line
    except (subprocess.TimeoutExpired, FileNotFoundError):
        pass

    # 4. Linux default location
    linux_path = "/usr/lib/git-core/git-http-backend"
    if os.path.isfile(linux_path) and os.access(linux_path, os.X_OK):
        return linux_path

    raise RuntimeError(
        "git-http-backend not found. Install git or set GIT_HTTP_BACKEND at the top of git-server.py."
    )


# Resolve once at startup so we fail fast if git isn't installed.
BACKEND_PATH = find_git_http_backend()
log.info("git-http-backend: %s", BACKEND_PATH)
log.info("Repository root:  %s", REPO_ROOT)


# ──────────────────────────────────────────────
# Request handler
# ──────────────────────────────────────────────

class GitHandler(BaseHTTPRequestHandler):
    """Handle git smart-HTTP protocol requests by delegating to git-http-backend."""

    # ── Routing ──────────────────────────────────────────────────────────────

    def do_GET(self):
        self._handle_request()

    def do_POST(self):
        self._handle_request()

    # ── Core handler ──────────────────────────────────────────────────────────

    def _handle_request(self):
        client_ip = self.client_address[0]
        log.info("%s  %s %s", client_ip, self.command, self.path)

        # Read request body (needed for git-receive-pack / git-upload-pack POST)
        content_length = int(self.headers.get("Content-Length", 0))
        request_body = self.rfile.read(content_length) if content_length > 0 else b""

        # Split path into PATH_INFO and QUERY_STRING
        if "?" in self.path:
            path_info, query_string = self.path.split("?", 1)
        else:
            path_info, query_string = self.path, ""

        # Build the CGI environment for git-http-backend
        env = {
            # System PATH so git-http-backend can find git sub-commands
            "PATH": os.environ.get("PATH", "/usr/bin:/bin"),
            # Where the bare repos live
            "GIT_PROJECT_ROOT": str(REPO_ROOT),
            # Export every repo without needing a git-daemon-export-ok file
            "GIT_HTTP_EXPORT_ALL": "1",
            # CGI standard variables
            "PATH_INFO": path_info,
            "QUERY_STRING": query_string,
            "REQUEST_METHOD": self.command,
            "CONTENT_TYPE": self.headers.get("Content-Type", ""),
            "CONTENT_LENGTH": str(content_length),
            # Optional but useful for some git versions
            "SERVER_PROTOCOL": self.request_version,
            "REMOTE_ADDR": client_ip,
        }

        try:
            # Spawn git-http-backend as a subprocess (CGI model)
            proc = subprocess.run(
                [BACKEND_PATH],
                input=request_body,
                capture_output=True,
                env=env,
            )
        except FileNotFoundError:
            log.error("git-http-backend not found at: %s", BACKEND_PATH)
            self._send_error(500, "Server configuration error: git-http-backend missing.")
            return
        except Exception as exc:
            log.error("Subprocess error: %s", exc)
            self._send_error(500, f"Internal server error: {exc}")
            return

        if proc.returncode != 0:
            stderr_msg = proc.stderr.decode(errors="replace").strip()
            log.warning(
                "git-http-backend exited %d for %s %s — %s",
                proc.returncode, self.command, self.path, stderr_msg,
            )
            self._send_error(500, f"git-http-backend error: {stderr_msg}")
            return

        # Parse the CGI response: headers are separated from body by a blank line
        response = proc.stdout
        header_end = response.find(b"\r\n\r\n")
        if header_end == -1:
            # Some versions use \n\n
            header_end = response.find(b"\n\n")
            separator_len = 2
        else:
            separator_len = 4

        if header_end == -1:
            log.error("Could not parse git-http-backend response headers")
            self._send_error(500, "Malformed response from git-http-backend.")
            return

        raw_headers = response[:header_end].decode(errors="replace")
        body = response[header_end + separator_len:]

        # Parse status line and headers from CGI output
        status_code = 200
        response_headers = []

        for line in raw_headers.splitlines():
            if line.lower().startswith("status:"):
                # e.g. "Status: 200 OK"
                try:
                    status_code = int(line.split(":", 1)[1].strip().split()[0])
                except (ValueError, IndexError):
                    pass
            else:
                if ":" in line:
                    name, _, value = line.partition(":")
                    response_headers.append((name.strip(), value.strip()))

        # Send HTTP response
        self.send_response(status_code)
        for name, value in response_headers:
            self.send_header(name, value)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

        log.info(
            "%s  → %d  (%d bytes)", client_ip, status_code, len(body)
        )

    # ── Helpers ───────────────────────────────────────────────────────────────

    def _send_error(self, code: int, message: str):
        body = message.encode()
        self.send_response(code)
        self.send_header("Content-Type", "text/plain")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, fmt, *args):
        # Suppress the default BaseHTTPRequestHandler logging; we use our own.
        pass


# ──────────────────────────────────────────────
# Entry point
# ──────────────────────────────────────────────

def main():
    if not REPO_ROOT.is_dir():
        log.warning(
            "Repository root '%s' does not exist. Run setup.sh first.", REPO_ROOT
        )

    server = HTTPServer((HOST, PORT), GitHandler)

    try:
        import socket
        hostname = socket.gethostname()
        local_ip = socket.gethostbyname(hostname)
    except Exception:
        local_ip = "<your-ip>"

    log.info("Git HTTP server listening on %s:%d", HOST, PORT)
    log.info("Local URL  : http://localhost:%d/<repo>.git", PORT)
    log.info("Network URL: http://%s:%d/<repo>.git", local_ip, PORT)
    log.info("Press Ctrl-C to stop.")

    try:
        server.serve_forever()
    except KeyboardInterrupt:
        log.info("Shutting down.")
        server.server_close()


if __name__ == "__main__":
    main()
