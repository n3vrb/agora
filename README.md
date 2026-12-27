# Agora

[Türkçe](README.tr.md)

Agora is a Windows desktop app for thinking aloud with AI characters. Open a table to explore an idea together or choose a character for a private conversation within the app. You can customize each character and choose the model that plays them.

## Install and open

Run the Windows x64 installer, [Agora_1.1.0_x64-setup.exe](https://github.com/n3vrb/agora/releases/download/v1.1.0/Agora_1.1.0_x64-setup.exe), and open **Agora** from the Start menu. The installer offers a desktop shortcut and installs Microsoft Edge WebView2 if needed. The app includes its Python service. The current installer is unsigned, so Windows SmartScreen may show a warning.

Closing the window hides it in the system tray. Open it again from the tray or use **Exit** to close the app and its local service. **Start with Windows** is available in the tray and defaults to off. The app targets desktop computers. There is no phone build.

## Connect your own model

Open **Settings → Connections** to check which providers are accessible. Install the provider’s CLI separately and sign in with your own account. Refresh the connection status, then open **Models** to assign a model. A character’s model is shared across its tables and direct chats. You can apply the same choice to all unassigned characters during setup.

| Provider | Connection |
| --- | --- |
| ChatGPT through Codex | Sign in with `codex login` using a ChatGPT account with Codex access. |
| Claude through Claude Code | Sign in with `claude auth login --claudeai` using a Claude account with Claude Code access. |
| Gemini through Google Antigravity | Sign in with `agy login` using your Antigravity account. |
| Ollama | Run `ollama serve`, pull a model with `ollama pull <model>`, then select that model. |
| GitHub Copilot | Enable this optional provider, then sign in to the Copilot CLI with `/login`. |
| OpenRouter | Enable this optional paid provider and set your `OPENROUTER_API_KEY` environment variable before starting Agora. Choose an OpenRouter model ID. |

Cloud providers receive conversation context so characters can answer in character. Local CLI sessions use the quotas and billing settings on your account. The **Usage** screen counts stored replies by provider and model. Check your provider’s account for quotas and charges. Select Ollama for every participant in a table to keep that conversation’s model requests local.

## Conversations and characters

- Create or edit a table with two or more characters. Choose a name under **One to one** for a separate conversation.
- Use **Reply** to ask the author of a message, or use **@** to name participants. Type `@herkes` to invite everyone. Use `/detay` for a detailed answer.
- **Free discussion** lets characters respond to each other, up to a limit of 2–10 replies. Use **Stop** to end a turn.
- Use **Characters** to create or edit names, avatars, prompts, interests, tone, style and perspective. Import and export character definitions as JSON.
- **Settings → Memory** searches the active conversation. **Appearance** switches between Turkish and English and between light and dark themes.

## Local data

Conversations and settings are stored under `%USERPROFILE%\.agora`. Override that location with `AGORA_DATA`. The service listens on `127.0.0.1`. The desktop app uses a dynamically assigned port. **Altay** appears in Integrations as a disabled preview. Its integration contract is described in [Altay integration](docs/altay.md).

The first run imports earlier Agora settings and messages from the same data folder, including committed SQLite write-ahead log data. It reads the originals without changing them and saves copies in `legacy-backups`. Agora stores the imported data and new conversations in `agora-v2.sqlite3`. If you used the earlier Hermes-backed version, close it before starting this version and continue your conversations here after the import. New installations run independently of Hermes.

## Develop and build

From the source directory, open `Agora.cmd` with Python 3.10 or newer installed, or run:

```powershell
python -m pip install pypdf==6.19.0
python -X utf8 agora.py --open
```

The source launcher uses port 8741 by default. Set `AGORA_PORT` and `AGORA_DATA` to start an isolated instance. Run the backend tests with `python -X utf8 -m unittest -v test_agora test_documents test_monitor`.

Build the x64 installer with PowerShell 7, Python, Node.js and npm, Rust MSVC and Visual Studio C++ Build Tools:

```powershell
pwsh -File .\desktop\build.ps1
```

The installer is written to `desktop/dist/Agora_1.1.0_x64-setup.exe`. See [Windows packaging](desktop/README.md) for build options.

## Shared files and live allowances

Use the paperclip to upload PDF, TXT, MD or CSV files up to 12 MB each. Select up to three at a time. Deselect to stop sharing on future turns or delete from the table’s file menu.

Text is extracted once on your computer and stored per table. Scans require OCR first. Each turn selects relevant passages or samples across pages for summaries. Each responding model receives the same excerpts, up to 4,200 characters total per request. Each call uses provider quota. This does not guarantee complete document coverage. Deleting the file leaves any quotations already in chat history.

Choose a provider and model per character under **Settings → Models**. Codex and Antigravity options come from installed CLIs. The **Usage** panel refreshes roughly once a minute while open. Remaining percentages and reset times reported by the CLIs are separate from Agora reply counts. Check your provider account if unavailable. Antigravity’s Claude and GPT pool is separate from direct Claude and ChatGPT subscriptions.
