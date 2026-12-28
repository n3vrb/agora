# Agora

[Türkçe](README.tr.md)

Agora is a Windows desktop app for thinking aloud with AI characters. Open a table to explore an idea together or choose a character for a private conversation within the app. You can customize each character and choose the model that plays them.

## Install and open

Download the Windows x64 installer from [GitHub Releases (latest)](https://github.com/n3vrb/agora/releases/latest) and open **Agora** from the Start menu. The installer offers a desktop shortcut and installs Microsoft Edge WebView2 if needed. The app includes its Python service. The current installer is unsigned, so Windows SmartScreen may show a warning.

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
- In **Free discussion**, the first characters write at the same time: one answers you directly, one builds on your idea and at most one raises a doubt. Then they react to each other, and the last one leaves you with a conclusion, draft or next step and asks you a question. On **Automatic**, a round runs from 1 to 8 messages depending on what you write and ends early when nothing new comes up. You can also choose a strict maximum from 2 to 10. Characters you mention by name and `/vote` are not limited by it.
- Files you attach stay in the table’s memory. Files and older messages are summarized once and every character uses that shared summary. Ask for the source to see file names and pages.
- Use **Stop** to end a turn.
- Use **Characters** to create or edit names, avatars, prompts, interests, tone, style and perspective. Import and export character definitions as JSON.
- **Settings → Memory** searches the active conversation. **Appearance** switches between Turkish and English and between light and dark themes.

## Local data

Conversations and settings are stored under `%USERPROFILE%\.agora`. Override that location with `AGORA_DATA`. The service listens on `127.0.0.1`. The desktop app uses a dynamically assigned port. **Altay** appears in Integrations as a disabled preview. Its integration contract is described in [Altay integration](docs/altay.md).

The first run imports earlier Agora settings and messages from the same data folder, including committed SQLite write-ahead log data. It reads the originals without changing them and saves copies in `legacy-backups`. Agora stores the imported data and new conversations in `agora-v2.sqlite3`. If you used the earlier Hermes-backed version, close it before starting this version and continue your conversations here after the import. New installations run independently of Hermes.

## Develop and build

From the source directory on Windows, open `Agora.cmd` with Python 3.10 or newer and `pypdf`, `Pillow 13.0.0`, and `pypdfium2 5.15.2` installed, or run:

```powershell
python -m pip install pypdf==6.19.0 Pillow==13.0.0 pypdfium2==5.15.2
python -X utf8 agora.py --open
```

The source launcher uses port 8741 by default. Set `AGORA_PORT` and `AGORA_DATA` to start an isolated instance. Run the backend tests with `python -X utf8 -m unittest -v test_agora test_documents test_monitor test_ocr`.

Build the local 1.3.2 x64 installer with PowerShell 7, Python (with `pypdf`, `Pillow 13.0.0`, and `pypdfium2 5.15.2`), Node.js and npm, Rust MSVC and Visual Studio C++ Build Tools:

```powershell
pwsh -File .\desktop\build.ps1
```

The local build writes the installer to `desktop/dist/Agora_1.3.2_x64-setup.exe`. See [Windows packaging](desktop/README.md) for build options.

## Shared files and live allowances

Use the paperclip to upload PDF, Word (.docx), PowerPoint (.pptx), Excel (.xlsx), TXT, MD, CSV or image files up to 50 MB each, ten per message. An identical file isn’t added twice, and a new version offers to replace the old one. You can also add the address of a public web page; it is opened directly from your computer, and pages that need a sign-in aren’t read. If part of a long file was left out, the paperclip menu says so and can process the rest. Deselect to stop sharing on future turns or delete from the table’s file menu.

Text is extracted once on your computer and stored per table. From version 1.1.1, Windows OCR automatically reads pages without extractable text using an installed recognition language. Check names and numbers against the original scan. Each turn selects relevant passages or samples across pages for summaries. Each responding model receives the same excerpts, up to 4,200 characters total per request. Each call uses provider quota. This does not guarantee complete document coverage. Deleting the file leaves any quotations already in chat history.

Choose a provider and model per character under **Settings → Models**. Codex and Antigravity options come from installed CLIs. The **Usage** panel refreshes roughly once a minute while open. Remaining percentages and reset times reported by the CLIs are separate from Agora reply counts. Check your provider account if unavailable. Antigravity’s Claude and GPT pool is separate from direct Claude and ChatGPT subscriptions.

## Group chat and table memory

You can write while characters are still writing; the group drops what was unfinished and turns to your new message. React with emojis, pin important messages, or ask everyone for a short vote with `/vote <question>`. A vote makes one model call per character at the table.

The **table memory** panel shows the table’s instructions, pinned messages, file summaries and chat notes, all editable. They are sent to the characters’ models with each message. A model summarizes long files once and longer chats from time to time.

## Visual analysis and PDF images (1.2.0)

Version 1.2.0 adds visual input for **JPG**, **PNG**, and **WEBP** images alongside **PDF** files. Add images via file upload, paste a screenshot with `Ctrl+V`, or drag and drop them into the conversation.

- **Economical default analyzer and group cache:** By default, a single analyzer model (chosen automatically or set to a specific model) inspects an image once. The resulting description is cached per group and shared across participants instead of sending the image to every model on every turn.
- **Direct and council inspection:** Ask a specific character to inspect the image directly with `@Feynman /incele` or `@Feynman sen de bir incele`. Council-wide direct inspection runs only for members whose assigned models support image input and carries higher token/quota cost because the visual is sent to multiple models.
- **Data flow, local storage, and privacy:** Original visual content is resized before being sent to the selected model(s) (the analyzer, a directly asked character, or supported council members). Uploaded files, extracted visuals, and cached descriptions are stored locally in your Agora data folder. Cloud providers receive the resized visual under your account; avoid sharing sensitive or private visuals with cloud models.
- **Limits and uncertainty:** Visual analysis can misread small text, numbers, labels, or charts—verify important details against the original image or PDF. Not all graphics in PDFs are detected automatically (for example, some vector figures or complex layouts may be missed). Images inside PDFs uploaded before 1.2.0 may need to be re-uploaded to be inspected. Agora makes no blanket accuracy, coverage, or quota/cost guarantees; actual behavior and usage depend on the selected model(s) and provider limits.
