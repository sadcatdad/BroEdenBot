#!/usr/bin/env python3
"""Launch the private Bro Eden MCP server using the existing deploy SSH route."""
from __future__ import annotations

import argparse
import os
import shlex
import subprocess
import sys

from bebotrestart import deployment_route


def connector_command(route, root):
    # MCP stdio needs raw streams, never a TTY or interactive password prompt.
    route = [word for word in route if word not in ("-t", "-tt", "-T")]
    route[1:1] = ["-T", "-o", "BatchMode=yes", "-o", "ConnectTimeout=10"]
    if "\n" in root or not (root.startswith("/") or root.startswith("~/")):
        raise ValueError("Deploy route must use an absolute or home-relative server directory.")
    remote_root = '"$HOME"/' + shlex.quote(root[2:]) if root.startswith("~/") else shlex.quote(root)
    remote = f"cd -- {remote_root} && exec python3 -B source/scripts/broeden_mcp.py --config mcp-owner.json"
    return [*route, remote]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ssh-target", help="Explicit SSH host alias for a dedicated account; otherwise reuse bebotdeploy.")
    parser.add_argument("--server-root", help="Absolute server runtime path (required with --ssh-target).")
    args = parser.parse_args()
    try:
        if args.ssh_target:
            if args.ssh_target.startswith("-") or not args.server_root:
                raise ValueError("An SSH host alias and absolute server root are required.")
            route, root = ["ssh", args.ssh_target], args.server_root
        else:
            if args.server_root:
                raise ValueError("--server-root requires --ssh-target.")
            result = subprocess.run(["zsh", "-ic", "whence -f bebotdeploy"], check=True, capture_output=True, text=True)
            route, root = deployment_route(result.stdout)
        command = connector_command(route, root)
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        print("Could not prepare the Bro Eden MCP SSH connection: " + type(error).__name__, file=sys.stderr)
        return 1
    os.execvp(command[0], command)


if __name__ == "__main__":
    raise SystemExit(main())
