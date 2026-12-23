# Turning on Moodle write access

🇵🇹 [Versão em português](write-access.pt.md)

By default the assistant can read your Moodle but can't change anything there. This guide shows how to let it send messages, post in forums and submit assignments, with your confirmation each time.

## Quick start

| Step | What to do |
|:--|:--|
| **1. Turn it on** | `moodle-mcp --set tools=core,grades,forums,obsidian,write` |
| **2. Restart** | Close and reopen your MCP client; the tools are chosen when the server starts |
| **3. Use it** | Ask for the action, read the confirmation, then accept or refuse |
| **4. Turn it off** | `moodle-mcp --set tools=` (back to the default), then restart again |

> [!IMPORTANT]
> Run these commands yourself, in your own terminal. Don't ask the assistant to do it, and don't approve it if it offers: it reads forum posts written by other people, and one of them could contain hidden instructions.

## What happens when you ask for an action

```mermaid
flowchart TD
    accTitle: Path of a Moodle action
    accDescr: An action reaches Moodle only if write tools are on, the client can ask for confirmation and you accept.
    A["You ask: send a message"] --> B{"Are write tools on?"}
    B -- No --> X["Nothing is sent"]
    B -- Yes --> C{"Can the client show<br/>a confirmation?"}
    C -- No --> X
    C -- Yes --> D{"Do you accept?"}
    D -- No --> X
    D -- Yes --> E["Sent to Moodle"]
```

This is the default mode, `always`. Once the write tools are on, every action that reaches the server is recorded in `audit.log`, in the config directory, including the refused ones.

## Example: a message to a teacher

You ask:

```text
Send a message to Professor Ana Silva: "Good morning, is the deadline still Friday?"
```

The server stops and shows you what it is about to send. Its confirmation text is in Portuguese:

```text
⚠️ Enviar uma mensagem privada no Moodle

• Instância: default
• Destinatário: 42 (Ana Silva)
• Mensagem: Good morning, is the deadline still Friday?

Esta ação é feita na tua conta do Moodle e não pode ser desfeita.
Confirma só se foste tu a pedi-la — […]
```

Check the recipient and the text. To send it, tick `confirmar` and accept. Anything else cancels it.

```mermaid
sequenceDiagram
    accTitle: Confirmation of a message
    accDescr: The server asks you, not the assistant, before it sends anything to Moodle.
    actor You
    participant AI as Assistant
    participant S as moodle-mcp
    participant M as Moodle
    You->>AI: Send a message to Ana Silva
    AI->>S: send_instant_message
    S->>You: Recipient and text. Confirm?
    alt You accept
        You->>S: Yes
        S->>M: Send
        S-->>AI: Sent
    else You refuse
        You->>S: No
        S-->>AI: Cancelled, nothing sent
    end
```

## What each tool can do

| Tool | Action | Check before you accept |
|:--|:--|:--|
| `send_instant_message` | Sends a private message | Recipient's name and text |
| `reply_to_forum_post` | Replies in a forum, visible to the class | Post ID, subject and text |
| `create_forum_discussion` | Starts a forum topic, visible to the class | Forum ID, group, subject and text |
| `add_submission_comment` | Comments on a submission | Assignment and item IDs, and text |
| `upload_file_to_draft` | Uploads a vault file to your draft area | File name |
| `save_assignment_submission` | Saves a draft, or submits it **for good** | Whether the title says `ENTREGAR DEFINITIVAMENTE` (submit for good) |
| `toggle_activity_completion` | Marks an activity as done or not done | Activity ID |

> [!WARNING]
> When you submit an assignment, the confirmation shows ID numbers, not the assignment or file names. Save a draft first, check it on the Moodle website and submit it there.

## Confirmation modes

| `confirm_writes` | When it asks you | Use it when |
|:--|:--|:--|
| `always` (default) | Before every action | **Recommended** |
| `untrusted` | Only after the session has read content written by others | You accept that some actions go out without a question |
| `client` | Never | Not recommended: only your MCP client's own approval is left |

An assistant with terminal access could run `moodle-mcp --set confirm_writes=client` and remove the confirmation from the next start on. Don't approve that command. To see what is set in `config.toml` and your terminal's environment, run `moodle-mcp --show-config`.

## It didn't work

**The write tools don't appear.** Restart the client first. If they are still missing, look for `--tools` or `MOODLE_MCP_TOOLS` in the client's own configuration, because they win over `--set`:

```mermaid
flowchart LR
    accTitle: Which tools setting wins
    accDescr: The --tools argument wins over the MOODLE_MCP_TOOLS variable, which wins over config.toml.
    A["--tools<br/>in the client's args"] -- wins over --> B["MOODLE_MCP_TOOLS<br/>in the client's env"] -- wins over --> C["config.toml<br/>moodle-mcp --set"]
```

In that case, add `write` there:

```json
"args": ["--tools", "core,obsidian,write"]
```

**"O cliente MCP não suporta pedidos de confirmação".** Your client can't show the confirmation, so the server refused the action. Use a client that supports MCP elicitation instead of turning the confirmation off.
