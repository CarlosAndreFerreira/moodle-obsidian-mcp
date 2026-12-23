# Moodle + Obsidian

Gives Claude read access to your **Moodle** courses and keeps an **Obsidian** vault in sync with them: a dashboard with every course, grade and deadline, one note per course, a "what changed" note after each sync, a `.ics` calendar of deadlines and Obsidian Tasks. It works with universities that log in through SSO (Entra ID, SAML, Shibboleth, CAS), where students can't create an API token by hand.

This plugin runs the open-source MCP server [moodle-obsidian-mcp](https://github.com/CarlosAndreFerreira/moodle-obsidian-mcp) on your computer and adds a `moodle-weekly-review` skill.

## Examples

Ask Claude in your own words, for example:

- **"What is due in my courses in the next two weeks, and what haven't I submitted yet?"** Claude reads your deadlines and submission status and lists them by date.
- **"Sync my Moodle and tell me what changed since last time."** Claude updates the notes in your vault and summarises new grades, moved deadlines, new materials and forum replies.
- **"Has the professor said anything in the forums about the format of the first assignment?"** Claude searches the course forums and quotes the posts it found.
- **"Do my weekly review."** The `moodle-weekly-review` skill syncs, summarises the changes and proposes a study plan for the week.

## Requirements

- [uv](https://docs.astral.sh/uv/getting-started/installation/) and Python 3.11 or newer, both already installed. The plugin doesn't download Python for you.
- A Moodle with Web Services and the mobile app service enabled.

## Setup

In Claude Code you can also install it straight from the repository:

```text
/plugin install moodle-obsidian --marketplace CarlosAndreFerreira/moodle-obsidian-mcp
```

1. When you enable the plugin, choose your Obsidian vault folder and the note language.
2. Log in to Moodle once. Install the command-line tool and start the browser login (SSO included):

   ```bash
   uv tool install "moodle-obsidian-mcp[pdf]"
   moodle-mcp --install-handler
   moodle-mcp --login
   ```

   The token is stored in your user config folder with `0600` permissions and never passes through Claude. If your Moodle shows you a token, you can paste it in the plugin settings instead.

## What it runs, sends and writes

- **Runs** `server.py` with `uv run`, which downloads `moodle-obsidian-mcp` and its dependencies from PyPI the first time, at the exact versions and hashes in `uv.lock`, and runs the server locally over stdio. The plugin runs it without the optional `[pdf]` extra (PyMuPDF, AGPL): downloaded PDFs are saved, but not converted to searchable Markdown notes. For that, install the command-line tool with `[pdf]` (step 2) and use it as your MCP server instead.
- **Sends** requests only to the Moodle address you configured, with your token. There is no telemetry and no other server. What the tools return goes to Claude, as in any conversation. See the [privacy policy](https://github.com/CarlosAndreFerreira/moodle-obsidian-mcp/blob/main/PRIVACY.md).
- **Writes** only inside the vault folder you chose (notes, the `.ics` calendar, downloaded course materials, and a `.moodle-mcp/` state folder).
- **Read-only by default.** Tools that act on Moodle (submitting, posting, messaging) are off unless you enable the `write` toolset, and even then each action asks for your confirmation. See [how to turn it on](https://github.com/CarlosAndreFerreira/moodle-obsidian-mcp/blob/main/docs/write-access.md).

## Troubleshooting

- **The server doesn't start:** check that `uv --version` and `python3 --version` (3.11 or newer) work in a terminal, then restart Claude. The first start takes longer because it downloads the packages.
- **"Token not configured" or "token refused":** run `moodle-mcp --login` again. Tokens expire or can be revoked by the university.
- **A function isn't available for your account:** your university hasn't enabled it in Moodle's mobile service. The other tools keep working.
- **Anything else:** open an [issue](https://github.com/CarlosAndreFerreira/moodle-obsidian-mcp/issues), without tokens or personal data.

Full documentation, security notes and the changelog: <https://github.com/CarlosAndreFerreira/moodle-obsidian-mcp>.

Moodle and Obsidian are trademarks of their respective owners. This plugin is an independent project, not affiliated with or endorsed by either.
