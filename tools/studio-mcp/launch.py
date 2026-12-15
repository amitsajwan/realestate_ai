"""What Claude Desktop starts: bring this copy up to the latest `main`, then run server.py.

The assistant runs from its own small copy of the repo (install.ps1 makes it: a sparse clone holding only tools/studio-mcp, in
%USERPROFILE%\\.avasetu\\studio-mcp), never from a working checkout, whose branch changes with whatever work is going on there
(14 Dec 2026: the shared checkout sat on another branch and the new message tools never reached Claude Desktop). Each start
fetches origin/main and checks it out, so a restart of Claude Desktop is all an update needs. Offline, or on any git error,
the copy already there runs. Nothing is written to stdout before the server starts: stdout is the MCP channel.
"""
import os
import runpy
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
MARK = ".avasetu-assistant-copy"   # in the clone's root: only such a copy is ever reset to main


def _root() -> str:
    return os.path.dirname(os.path.dirname(HERE))


def update() -> str:
    root = _root()
    if not os.path.exists(os.path.join(root, MARK)):
        return "not a dedicated copy: left as it is"
    git = ["git", "-C", root]
    try:
        subprocess.run(git + ["fetch", "--quiet", "origin", "main"], timeout=25, check=True,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        subprocess.run(git + ["checkout", "--quiet", "--force", "--detach", "origin/main"], timeout=25, check=True,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        head = subprocess.run(git + ["rev-parse", "--short", "HEAD"], timeout=10, capture_output=True, text=True).stdout.strip()
        return f"updated to main {head}"
    except Exception as e:  # noqa: BLE001 (offline, git missing: run what is here)
        return f"not updated ({type(e).__name__}): running the copy already here"


if __name__ == "__main__":
    print(f"avasetu-studio launch: {update()}", file=sys.stderr)
    sys.path.insert(0, HERE)
    runpy.run_path(os.path.join(HERE, "server.py"), run_name="__main__")
