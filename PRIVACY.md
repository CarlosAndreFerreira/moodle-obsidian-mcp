# Privacy policy

*Last updated: 2026-12-22. Applies to the `moodle-obsidian-mcp` server and the "Moodle + Obsidian" plugin for Claude.*

The software runs entirely on your computer. Its author operates no server for it, receives none of your data, and includes no telemetry, analytics or advertising.

## What it reads

With your own Moodle account and token, it reads what your account can already see:

- your profile (name, username, user ID), courses, grades, submissions, quizzes, completion status, calendar and messages;
- course materials, assignment briefs and forum posts, including posts written by other people;
- for course participants: only ID, name, roles and groups. Emails and other profile fields are dropped before the result reaches the AI assistant.

It also reads files in the Obsidian vault folder you choose, when needed to update its notes or to upload a file you asked it to upload.

## Where the data goes

| Destination | What is sent | When |
|:---|:---|:---|
| Your Moodle server | Your token and the request | On every Moodle call. The token is only sent to the Moodle address you configured. |
| Your AI client (for example Claude) and its provider | The results of the tools the assistant calls, which can include grades, messages and forum posts | When the assistant uses a tool. The provider's own privacy policy applies, for example [Anthropic's](https://www.anthropic.com/legal/privacy). |
| PyPI | A normal package download, with no Moodle data | On installation and updates. |

Tokens and other known credential fields are removed from tool results. Nothing is sent to the author or to any other party.

## What is stored, and for how long

Everything is stored on your computer and stays there until you delete it:

- **In your vault:** the notes, calendar and course materials it creates, and a `.moodle-mcp/` folder with the sync state and backups of older notes.
- **In the configuration folder** (`moodle-mcp --show-config` prints its location):
  - `config.toml`: your settings;
  - `credentials.json`: your Moodle token, readable only by your user on Linux and macOS;
  - `last_auth.log` and `last_sync.log`: the result of the last login and the last scheduled sync;
  - `audit.log`: actions taken on Moodle on your behalf, with up to 500 characters of each value, such as the text of a message. It rotates at 1 MB, keeping one older file.
- **In the plugin settings:** a Moodle token, only if you choose to paste one there. Claude stores it as a sensitive option.

## Deleting your data

1. Run `moodle-mcp --unschedule` and `moodle-mcp --uninstall-handler` if you used those features.
2. Uninstall the plugin or the package.
3. Delete the configuration folder and, if you want, the notes and the `.moodle-mcp/` folder in your vault.
4. To revoke the token itself, reset it in Moodle under **Preferences → Security keys**, if your university offers that page.

Conversations held with an AI assistant are kept or deleted under that provider's rules.

## Other people's data

Courses contain other people's names, posts and messages. Use the software only as your university's rules allow, and don't publish your vault without checking what it contains.

## Changes and contact

Changes to this policy are recorded in this file's [history](https://github.com/CarlosAndreFerreira/moodle-obsidian-mcp/commits/main/PRIVACY.md). For questions, open an [issue](https://github.com/CarlosAndreFerreira/moodle-obsidian-mcp/issues) without personal data. For security problems, use the private channel in [SECURITY.md](https://github.com/CarlosAndreFerreira/moodle-obsidian-mcp/blob/main/SECURITY.md).
