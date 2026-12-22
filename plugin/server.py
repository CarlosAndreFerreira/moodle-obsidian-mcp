"""Start the Moodle MCP server from the packages pinned in uv.lock.

The server itself is the open-source package `moodle-obsidian-mcp`:
https://github.com/CarlosAndreFerreira/moodle-obsidian-mcp
"""

from moodle_mcp.server import main

if __name__ == "__main__":
    raise SystemExit(main())
