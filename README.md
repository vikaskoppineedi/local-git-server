# Local Git HTTP Server

A lightweight Python script that turns any Mac or Linux machine into a Git server for your home network. It wraps `git-http-backend` (the same CGI binary used by GitHub's server-side tooling) and serves it over plain HTTP — no SSH keys, no complex config, no external dependencies beyond Python 3 and Git.

Use it as a central hub: push from any device, pull on any other device.

---

## How it works

```
[Windows PC / iPad / any device]
        git push / git pull
               │
               ▼  HTTP on port 9172
     ┌─────────────────────┐
     │   git-server.py     │  ← Python HTTPServer
     │  (your Mac/Linux)   │
     │  git-http-backend   │  ← Git's built-in CGI handler
     │  ~/git-repos/*.git  │  ← bare repositories on disk
     └─────────────────────┘
```

`git-server.py` receives HTTP requests, sets up the CGI environment that `git-http-backend` expects, spawns it as a subprocess, and streams the response back to the client. Both `git push` (receive-pack) and `git pull`/`git clone` (upload-pack) are supported.

---

## Requirements

- Python 3.6+
- Git (the `git-http-backend` binary must be reachable — it ships with standard Git installs)

---

## Setup

Run once to create the repository directory and an example bare repo:

```bash
bash setup.sh
```

This:
1. Creates `~/git-repos/`
2. Initialises `~/git-repos/my-project.git` (a bare repository)
3. Enables HTTP push and pull on that repo
4. Makes `git-server.py` executable

To add more repositories later:

```bash
git init --bare ~/git-repos/another-project.git
git -C ~/git-repos/another-project.git config http.receivepack true
git -C ~/git-repos/another-project.git config http.uploadpack true
```

---

## Starting the server

```bash
python3 git-server.py
```

The server prints its local and network URLs on startup:

```
2026-03-03 10:00:00  INFO     git-http-backend: /Library/Developer/CommandLineTools/usr/libexec/git-core/git-http-backend
2026-03-03 10:00:00  INFO     Repository root:  /Users/you/git-repos
2026-03-03 10:00:00  INFO     Git HTTP server listening on 0.0.0.0:9172
2026-03-03 10:00:00  INFO     Local URL  : http://localhost:9172/<repo>.git
2026-03-03 10:00:00  INFO     Network URL: http://192.168.1.42:9172/<repo>.git
```

Stop with `Ctrl-C`.

---

## Usage

Replace `<server-ip>` with the IP shown in the server's startup log (e.g. `192.168.1.42`).

### A — Push from a remote machine TO the server

```bash
# On your Windows PC, iPad, or any other device:
git remote add work http://<server-ip>:9172/my-project.git
git push work master
```

### B — Push from the server machine itself

```bash
# On the Mac/Linux machine running git-server.py:
cd ~/my-local-working-copy
git remote add local http://localhost:9172/my-project.git
git push local master
```

### C — Pull from the server to another device

```bash
git remote add work http://<server-ip>:9172/my-project.git
git pull work master
```

### D — Clone to a working directory on the server

```bash
# Direct filesystem clone (fastest, no network):
git clone ~/git-repos/my-project.git ~/projects/my-project

# Or via HTTP (same as a remote client would do):
git clone http://localhost:9172/my-project.git ~/projects/my-project
```

---

## Complete workflow example

**Scenario:** you write code on a Windows home PC and need it on your Mac work laptop.

```
[Windows home PC]
  cd C:\projects\my-project
  git remote add work http://192.168.1.42:9172/my-project.git
  git push work master

[Mac work laptop — the server]
  cd ~/projects/my-project          # local working copy
  git pull                          # pulls from origin (wherever that is)

  # Or pull from the server's own bare repo:
  git remote add local http://localhost:9172/my-project.git
  git pull local master
```

**Scenario:** sync to an iPad (using Working Copy or similar):

```
Remote URL: http://192.168.1.42:9172/my-project.git
→ Clone or pull as normal
```

---

## Configuration

At the top of `git-server.py`:

| Variable | Default | Description |
|---|---|---|
| `PORT` | `9172` | TCP port to listen on |
| `HOST` | `0.0.0.0` | Bind address (`0.0.0.0` = all interfaces) |
| `REPO_ROOT` | `~/git-repos` | Directory containing bare `.git` repos |
| `GIT_HTTP_BACKEND` | `""` (auto-detect) | Explicit path to `git-http-backend` binary |

---

## Troubleshooting

### "Connection refused" from another machine

The server is not reachable. Check:

1. **The server is running** — you should see log output in the terminal.
2. **Firewall is allowing port 9172** — on macOS:
   ```bash
   # System Settings → Network → Firewall → Options → add python3 or allow port 9172
   # Or temporarily disable the firewall for testing
   sudo /usr/libexec/ApplicationFirewall/socketfilterfw --add $(which python3)
   sudo /usr/libexec/ApplicationFirewall/socketfilterfw --unblockapp $(which python3)
   ```
   On Linux (ufw):
   ```bash
   sudo ufw allow 9172/tcp
   ```
3. **Correct IP address** — use the IP printed by the server at startup, not `localhost`.

### "Repository not found" (404)

- The `.git` suffix is required: `http://host:9172/my-project.git`
- The bare repo must exist under `~/git-repos/`: `ls ~/git-repos/`
- Run `setup.sh` again if the directory is missing.

### "git-http-backend not found"

Git is not installed, or is installed in an unusual location. Either:
- Install git (`brew install git` / `apt install git`)
- Set `GIT_HTTP_BACKEND` at the top of `git-server.py` to the full path

Find it with: `find / -name git-http-backend 2>/dev/null`

### Push rejected: "unpack failed"

Make sure `http.receivepack` is enabled on the target repo:

```bash
git -C ~/git-repos/my-project.git config http.receivepack true
```

### Permission denied on `~/git-repos`

```bash
chmod -R u+rw ~/git-repos
```

---

## Security note

This server has **no authentication**. Anyone on the same network can push or pull. This is fine for a trusted home or office LAN. Do **not** expose port 9172 to the public internet without adding authentication middleware.
