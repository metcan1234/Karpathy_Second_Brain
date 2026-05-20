# Yedek Beyin (Karpathy Second Brain)

**A local LLM-powered personal wiki over your Obsidian vault — no vector database, no LangChain, no wrappers around the API. Your notes are the context; Claude is the interface.**

[![Python](https://img.shields.io/badge/Python-3.10%2B-blue?logo=python&logoColor=white)](https://www.python.org/)
[![Anthropic](https://img.shields.io/badge/Anthropic-Claude%20API-d4a574)](https://docs.anthropic.com/)

---

## Philosophy: Andrej Karpathy's LLM Wiki

[Andrej Karpathy](https://karpathy.ai/) popularized a deliberately **minimal** approach to personal knowledge assistants: instead of bolting on retrieval pipelines, embedding stores, and agent frameworks, you give the model **direct access to your own writing** and ask it to reason *from that corpus*.

The core ideas recruiters and reviewers should recognize:

| Principle | What it means in practice |
|-----------|---------------------------|
| **Your notes are the source of truth** | The model's job is to read *your* Markdown, not the open web. Answers should be grounded in what you actually wrote. |
| **Full-context over RAG-by-default** | For a personal vault that fits in context, loading notes into the system prompt is simpler and often more faithful than chunking + vector search — no sync lag, no retrieval misses. |
| **Citations, not vibes** | When the assistant uses a fact, it should point to the file it came from — e.g. `(Projects/Second Brain.md)` — so you can verify and open the note in Obsidian. |
| **Honesty about gaps** | If the vault does not contain an answer, the assistant says so instead of inventing personal history. |
| **Thin infrastructure** | One script, one API, one vault path. Complexity lives in your notes, not in the toolchain. |

**Yedek Beyin** (*Turkish for "Backup Brain"*) implements that philosophy for a local **Obsidian** vault: scan every `.md` file, inject them into a single system prompt, and chat via the **official Anthropic Python SDK** with citation-focused instructions.

---

## What This Project Does

You maintain years of notes in Obsidian — folders, tags, wikilinks, daily logs. Keyword search finds strings; it does not *answer* questions across your knowledge graph.

This tool:

1. Recursively loads all Markdown notes from a directory you configure.
2. Strips YAML frontmatter and normalizes encoding (including Turkish text).
3. Builds a bounded context window (newest notes first).
4. Runs an interactive CLI chat where Claude answers with **filename citations** back to your vault.

**Problem solved:** Ask natural-language questions over your entire note corpus and get structured, verifiable answers tied to the files where you wrote things down.

---

## Architecture

```mermaid
flowchart TB
    subgraph local [Local — no cloud index]
        V[Obsidian vault .md files]
        S[scan_vault — os.walk + decode]
        B[build_notes_context — char budget]
        P[build_system_prompt]
    end
    subgraph api [Anthropic — direct SDK]
        C[Anthropic client]
        M[messages.create]
    end
    subgraph cli [CLI]
        H[Conversation history]
        U[User input loop]
    end
    V --> S --> B --> P
    P --> M
    U <--> H
    H --> M
    C --> M
    M --> R[Citation-backed reply]
```

### 1. Direct Anthropic Python SDK (no wrappers)

The app uses the **official** [`anthropic`](https://github.com/anthropics/anthropic-python) package only:

- `Anthropic(api_key=...)` for client construction
- `client.messages.create(model=..., max_tokens=..., system=..., messages=...)` for each turn

There is **no** LangChain, LlamaIndex, LiteLLM, or custom HTTP shim. Errors surface as `anthropic.APIError`; the chat loop pops the failed user turn and continues.

### 2. Local Obsidian vault ingestion

Configuration points `OBSIDIAN_VAULT_PATH` at your vault root. `scan_vault()`:

- Walks the directory tree with `os.walk`
- Collects every `*.md` file
- Strips Obsidian-style YAML frontmatter (`---` blocks)
- Skips empty bodies
- Stores relative paths (POSIX-style) for citations, e.g. `daily/2024-05-01.md`
- Sorts notes by **modification time** (newest first) before context assembly

No Obsidian plugin, sync service, or database is required — only a folder of Markdown on disk.

### 3. Turkish character encoding fallback

Notes are read as **bytes**, then decoded with a fixed fallback chain:

1. `utf-8` (standard)
2. `cp1254` (Windows Turkish)
3. `latin-1` (legacy / mixed encodings)

If all fail, the reader uses UTF-8 with `errors="replace"` so a single bad file does not crash the scan. This protects vaults edited on Turkish Windows locales or older exports.

### 4. Contextual token management

The project manages **two** limits explicitly (character budget for input context, token cap for model output):

| Control | Value | Behavior |
|---------|-------|----------|
| `MAX_NOTES_CONTEXT_CHARS` | 100,000 | Caps total note text injected into the system prompt |
| `MAX_OUTPUT_TOKENS` | 4,096 | Passed to `messages.create` as `max_tokens` |
| Note ordering | Newest `mtime` first | Prioritizes recent thinking when the vault exceeds the char budget |
| Single huge note | Hard truncate | If one note alone exceeds the budget, it is cut with `...[truncated]` |
| Omitted notes | Counted in status | System prompt includes a status line so the model knows coverage gaps |

Conversation **history** is kept in memory for the session (user/assistant turns); the vault context is fixed at startup in the system prompt.

---

## Features

| Feature | Description |
|---------|-------------|
| **Full-vault scan** | Every `.md` file under the vault path, recursively |
| **Frontmatter stripping** | YAML metadata blocks removed before injection |
| **Encoding resilience** | UTF-8 → CP1254 → Latin-1 → replace fallback |
| **Citation discipline** | System instructions require `(path/to/note.md)` references |
| **Bilingual UX** | Replies match the user's language (Turkish or English) |
| **Interactive CLI** | REPL until `exit`, `q`, or `quit` |
| **Predictable API cost** | Bounded context size; no embedding or re-indexing jobs |

---

## Tech Stack

- **Python 3.10+**
- **[Anthropic Python SDK](https://github.com/anthropics/anthropic-sdk-python)** — `messages.create` only
- **[python-dotenv](https://github.com/theskumar/python-dotenv)** — load `.env` locally
- **Obsidian** (or any Markdown folder) — knowledge source

No vector DB. No web server. No agent framework.

---

## Installation

### Prerequisites

- **Python 3.10+** ([python.org](https://www.python.org/downloads/))
- An **[Anthropic API key](https://console.anthropic.com/)**
- A local **Obsidian vault** (directory of `.md` files)

### 1. Clone the repository

```bash
git clone https://github.com/<your-username>/Karpathy_Second_Brain.git
cd Karpathy_Second_Brain
```

### 2. Create a virtual environment (recommended)

**macOS / Linux:**

```bash
python3 -m venv .venv
source .venv/bin/activate
```

**Windows (PowerShell):**

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
```

### 3. Install dependencies

```bash
pip install --upgrade pip
pip install -r requirements.txt
```

Pinned in `requirements.txt`:

- `anthropic>=0.49.0,<1.0.0`
- `python-dotenv>=1.0.1,<2.0.0`

### 4. Configure environment variables

Create a `.env` file in the project root (never commit this file — it is listed in `.gitignore`):

```env
ANTHROPIC_API_KEY=your_api_key_here
OBSIDIAN_VAULT_PATH=/absolute/path/to/your/obsidian/vault
CLAUDE_MODEL=claude-3-5-sonnet-20241022
```

| Variable | Required | Description |
|----------|----------|-------------|
| `ANTHROPIC_API_KEY` | Yes | Anthropic API key from the console |
| `OBSIDIAN_VAULT_PATH` | Yes | Absolute path to your vault directory |
| `CLAUDE_MODEL` | No | Model ID (default: `claude-3-5-sonnet-20241022`) |

Startup validation rejects missing keys, placeholder `your_api_key_here`, and non-directory vault paths.

### 5. Run the application

```bash
python main.py
```

**Entry point:** `main.py` — `main()` scans the vault, prints note/context stats, then starts the chat loop.

Example startup:

```
Scanning vault: C:\Users\you\Documents\MyVault
Found 247 markdown note(s).
Model: claude-3-5-sonnet-20241022
Vault has 247 notes; context includes the newest 89 (≈99,842 chars). 158 older note(s) omitted due to size limits.

Yedek Beyin hazır. Sorularınızı yazın.
Çıkmak için: exit veya q
```

---

## Example Session

```
You: What did I write about transformer architecture?

Second Brain:
Based on your notes:

- You summarized attention mechanisms in **(ML/Transformers.md)** — self-attention as weighted aggregation over token representations.
- Your study log **(daily/2024-03-12.md)** mentions completing Karpathy's "Let's build GPT" video series.
- **(Projects/NanoGPT.md)** tracks your plan to implement a minimal GPT from scratch in PyTorch.

Your vault doesn't cover positional encoding in depth; I can reason generally if helpful.

You: exit
Görüşmek üzere.
```

---

## Project Structure

```
Karpathy_Second_Brain/
├── main.py              # Vault scan, context build, Anthropic chat CLI
├── requirements.txt     # anthropic, python-dotenv
├── .env                 # Local secrets (gitignored — create yourself)
├── .gitignore
└── README.md
```

---

## Security Notes

- Keep `ANTHROPIC_API_KEY` in `.env` only; do not commit or share it.
- The app reads **all** Markdown under `OBSIDIAN_VAULT_PATH`; point it only at vaults you intend to send to the API.
- Vault content is included in the system prompt sent to Anthropic on each `messages.create` call.

---

## Limitations & Future Ideas

- **Context ceiling:** Vaults larger than ~100k characters of note text will omit older files (by design).
- **No incremental sync:** Restart the app to pick up newly edited notes.
- **CLI only:** No web UI or Obsidian plugin in this repo.

Reasonable extensions (not implemented here): watch-folder reload, per-folder inclusion rules, or a `.env.example` committed without secrets.

---

## Acknowledgments

Inspired by [Andrej Karpathy's LLM Wiki](https://karpathy.ai/) approach — minimal infrastructure, maximum leverage from your own writing.
