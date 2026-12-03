#!/usr/bin/env python3
"""Launch the private Bro Eden MCP server using the existing deploy SSH route."""
from __future__ import annotations

import argparse
import os
import shlex
import subprocess
import sys

from bebotrestart import deployment_route


# Run only during initial scope selection using the authenticated deploy route.
# This fixed, read-only query returns IDs, never knowledge content or secrets.
PUBLIC_KNOWLEDGE_IDS_CODE = """import sys
sys.path.insert(0, 'source/scripts')
from broeden_mcp import Connector, MAX_IDS, snowflake
with Connector('mcp-owner.json').db() as db:
    owners = db.execute("SELECT COUNT(*) FROM dashboard_users WHERE role='owner' AND status='active' AND auth_provider='password' AND access_source='legacy'").fetchone()[0]
    if owners != 1:
        raise SystemExit('No unique active protected Garden Owner.')
    ids = [str(row[0]) for row in db.execute("SELECT id FROM ai_kb_sources WHERE source_visibility='public' AND ai_enabled=1 ORDER BY id")]
if not ids or len(ids) > MAX_IDS or not all(snowflake(i) for i in ids):
    raise SystemExit('Public knowledge IDs unavailable or exceed the allowed scope size.')
print(','.join(ids))
"""


def connector_command(route, root, *, setup=False, setup_from_stdin=False, check=False, public_knowledge_ids=False):
    # MCP stdio and verification need raw streams. Interactive setup is the
    # only mode allowed to prompt for SSH credentials and private scope choices.
    route = [word for word in route if word not in ("-t", "-tt", "-T")]
    route[1:1] = (["-t", "-o", "ConnectTimeout=10"] if setup else
                  ["-T", "-o", "BatchMode=yes", "-o", "ConnectTimeout=10"])
    if "\n" in root or not (root.startswith("/") or root.startswith("~/")):
        raise ValueError("Deploy route must use an absolute or home-relative server directory.")
    remote_root = '"$HOME"/' + shlex.quote(root[2:]) if root.startswith("~/") else shlex.quote(root)
    if public_knowledge_ids:
        remote = f"cd -- {remote_root} && exec python3 -B -c {shlex.quote(PUBLIC_KNOWLEDGE_IDS_CODE)}"
    else:
        script = "broeden_mcp_setup.py" if setup or setup_from_stdin or check else "broeden_mcp.py"
        check_flag = " --check" if check else ""
        remote = f"cd -- {remote_root} && exec python3 -B source/scripts/{script} --config mcp-owner.json{check_flag}"
    return [*route, remote]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ssh-target", help="Explicit SSH host alias for a dedicated account; otherwise reuse bebotdeploy.")
    parser.add_argument("--server-root", help="Absolute server runtime path (required with --ssh-target).")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--setup", action="store_true", help="Launch the interactive private scope setup on the server.")
    mode.add_argument("--setup-from-stdin", action="store_true", help="Run the same setup with explicit scope answers from stdin, with no TTY.")
    mode.add_argument("--check", action="store_true", help="Verify noninteractive SSH and the server grant without editing anything.")
    mode.add_argument("--public-knowledge-ids", action="store_true", help="List only enabled public knowledge source IDs for initial setup.")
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
        command = connector_command(route, root, setup=args.setup, setup_from_stdin=args.setup_from_stdin, check=args.check, public_knowledge_ids=args.public_knowledge_ids)
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        print("Could not prepare the Bro Eden MCP SSH connection: " + type(error).__name__, file=sys.stderr)
        return 1
    os.execvp(command[0], command)


if __name__ == "__main__":
    raise SystemExit(main())
