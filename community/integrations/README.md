# Read Google Workspace in Nightfall Cortex

Use the official Google servers to find mail, check your schedule or look up
Drive files. Choose just the services you need. Setup is offline and leaves
each service disconnected at startup. Signing in and fetching data require
internet access. Your organization may restrict Google Cloud or MCP access.

## Connect for the first time

1. In [Google's personal setup guide](https://developers.google.com/workspace/guides/configure-mcp-servers),
   select **Set up personal mode**. Use a dedicated **Web application** OAuth
   client for Nightfall Cortex. Enable the Google APIs and MCP services for the apps
   you want. Select **Use this client for an AI-powered agent**.
2. Add this exact **Authorized redirect URI** and save the client.
   `http://127.0.0.1:19876/mcp/oauth/callback`
3. Download the OAuth client JSON to a private local folder. Keep it outside
   projects and sync folders. Never paste its contents into chat.
4. Close Nightfall Cortex. Open **Nightfall Cortex Connect** in the Linux
   application menu or Windows Start. Choose **2** for Gmail, **3** for
   Calendar, **4** for Drive or **5** for all three. Choose **6** to check
   local settings. Google setup requires Python 3.8 or newer. On Windows,
   include the `py` launcher. Skip to step 5 when the path prompt appears.

   **Terminal alternative** — Open a terminal in the folder containing this
   guide (`app/community/integrations` in an extracted release). Run the command
   for your system. Remove unwanted service names first.

   **Linux**

   ```sh
   python3 -I google.py setup gmail calendar drive
   ```

   **Windows**

   ```powershell
   py -3 -I google.py setup gmail calendar drive
   ```

5. Paste the full local path to the JSON file at the hidden prompt. Press
   Enter. No characters appear while you paste.
6. Open Nightfall Cortex in a trusted directory. Type `/mcps`. Highlight one
   server, such as `google_read_gmail`, and press **Space** to connect.
   Once the status requests sign-in, press **Enter** and follow Google's
   browser prompt. Review the account and read permissions before consenting.
   Cancel if asked to send, change or delete data. Finish one sign-in before
   starting the next. Press **Space** again to disconnect.

Try “List three recent email subjects”, “What’s on my calendar tomorrow?” or
“Find the file named trip plan in Drive”. Approve only the reads you want.
Use **once** to keep reviewing requests. The server may request additional
approval. Restarting Nightfall Cortex may require reconnecting or signing in again.

## Privacy and permissions

- [Gmail](https://developers.google.com/workspace/gmail/api/reference/mcp)
  requests read-only mail access to search threads, read messages or threads,
  and list labels.
- [Calendar](https://developers.google.com/workspace/calendar/api/v3/reference/mcp)
  requests read-only calendar list and event access to list calendars, find
  events and read them.
- [Drive](https://developers.google.com/workspace/drive/api/reference/mcp)
  requests read-only file access for search, recent files, metadata and
  downloads. This covers all files readable by that account.
- Each connector uses `/mcp/v1`. The helper adds a deny rule for its tools,
  followed by four specific read actions set to ask for approval. The OAuth
  request includes only read-only scopes. No write access or offline refresh
  scope is requested. Other config, permissions and saved approvals may
  affect prompts. Use a fresh client if you've previously granted broader
  permissions.
- Results can enter chat history and go to the selected model provider.
  Use a local model to keep inference local. Treat messages and file contents
  as untrusted data. Avoid opening untrusted workspaces with connected apps.
- The helper writes the client ID, rules and relative secret-file references
  to `opencode.json` and stores a local plaintext `.google_read_*.key` per
  service. Files are user-only on Linux and receive an account-specific ACL
  on Windows. Code running as you can read them. Keep the entire folder
  private. Google tokens are managed separately by Nightfall Cortex during sign-in.

## Check or remove

From this folder, use `python3 -I google.py status` to check local settings.
Use `/mcps` to check a live connection. To remove Gmail, disconnect and
sign out first, close Nightfall Cortex, then run `python3 -I google.py remove gmail`.
On Windows replace `python3` with `py -3`. Include multiple service names
to remove them together. Removal deletes the selected helper entries, rules
and key files. It leaves the original download, chats and saved sign-ins.
[Revoke access at Google](https://myaccount.google.com/connections) for a
complete disconnect. Revocation can affect every service sharing that client.

The default Nightfall Cortex settings directory is
`~/.config/larpcode-community` on Linux and
`%LOCALAPPDATA%\LarpCodeCommunityData\xdg\config\larpcode-community` on
Windows. An absolute `XDG_CONFIG_HOME` overrides the base folder. Run setup
with the same environment as the app. The helper accepts plain JSON and
preserves other settings, though formatting may change. It stops on JSONC,
conflicting settings, changed key files, links, unsafe paths or custom
OpenCode overrides. Resolve conflicts before trying again. If the callback
is busy, finish the other sign-in first. For redirect mismatch errors, verify
the exact URI in Google Cloud and download the updated client JSON.

Run `python3 -IB test_google.py` for offline checks using temporary fixtures.
