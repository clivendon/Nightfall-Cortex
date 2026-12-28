# Project checkpoints for Linux

Use this optional local MCP server to continue a project in another chat.
It keeps one short checkpoint per project. Python 3.10 or newer is enough.
No package installation or background service is required.

## Enable for one project

In a trusted project's local `opencode.json`, merge this entry into
`mcp.servers`. Replace both absolute paths. Keep machine-specific paths
out of shared configuration. The server stays off until you configure it.

```json
{
  "mcp": {
    "servers": {
      "project": {
        "type": "local",
        "protocol": "legacy",
        "codemode": false,
        "command": [
          "python3", "-IB", "/path/to/fork/community/projects/project.py",
          "--root", "/path/to/your/project",
          "--watch", "src/reader.py"
        ]
      }
    }
  }
}
```

Remove the `--watch` pair to save notes alone, or repeat it for up to 32
existing source files. Use relative paths in directories you own. Symlinks,
hidden paths, common private filenames, hard-linked files and group- or
world-writable inputs are refused. Restart the client after editing its config.

## Try it

1. Ask “Use checkpoint to save my goal of fixing missing labels. I updated
   the parser, six tests passed, and the next step is to check empty input.”
   The tool takes four short fields named `goal`, `completed`, `evidence` and
   `next_step`. Each successful call replaces the previous note for this root.
2. In a fresh chat for the same project, ask “Use resume. Tell me what changed
   and what to verify next.” Resume takes no arguments. Review the saved note as
   context. It grants no permission to take action.
3. Recheck earlier results when metadata is `changed`, `selection_changed`,
   `unavailable` or `untracked`. Even `unchanged` covers only the selected
   files' size and timestamps. The server never reads source contents, runs
   commands or edits the project.

## Privacy and removal

The server writes a private, **unencrypted** JSON file under
`$XDG_STATE_HOME/larpcode-community/projects` (default
`~/.local/state/larpcode-community/projects`). Its name is the SHA-256 of
the JSON-encoded absolute project path. The note includes a UTC timestamp
and optional metadata fingerprints. Moving a project starts a separate note.

The server has no network client. Your assistant can still pass tool
arguments and results to its configured provider. Use local inference for
private work. Keep chat history, sensitive data and raw output out of notes.
The text filter catches common patterns only. Enable the tool only in
trusted projects and review write requests in your client.

Remove the MCP entry and restart the client to disable it. To erase all
notes, remove the JSON files in that dedicated state folder. To check
the server without connecting a client, run `python3 -IB test_project.py`
from this directory. Tests use temporary projects and state.
