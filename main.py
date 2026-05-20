#!/usr/bin/env python3
"""
Yedek Beyin (Second Brain) — Karpathy-style LLM Wiki over an Obsidian vault.
Recursively loads Markdown notes and chats via the official Anthropic API.
"""

from __future__ import annotations

import os
import re
import sys
from dataclasses import dataclass
from pathlib import Path

from anthropic import Anthropic, APIError
from dotenv import load_dotenv

DEFAULT_MODEL = "claude-3-5-sonnet-20241022"
MAX_NOTES_CONTEXT_CHARS = 100_000
MAX_OUTPUT_TOKENS = 4096
ENCODINGS = ("utf-8", "cp1254", "latin-1")
FRONTMATTER_RE = re.compile(r"^---\s*\r?\n.*?\r?\n---\s*\r?\n", re.DOTALL)


@dataclass(frozen=True)
class Note:
    rel_name: str
    content: str
    mtime: float


def load_config() -> tuple[str, Path, str]:
    load_dotenv()

    api_key = os.getenv("ANTHROPIC_API_KEY", "").strip()
    vault_raw = os.getenv("OBSIDIAN_VAULT_PATH", "").strip()
    model = os.getenv("CLAUDE_MODEL", DEFAULT_MODEL).strip() or DEFAULT_MODEL

    missing: list[str] = []
    if not api_key or api_key == "your_api_key_here":
        missing.append("ANTHROPIC_API_KEY")
    if not vault_raw:
        missing.append("OBSIDIAN_VAULT_PATH")

    if missing:
        print(
            "Error: Required environment variable(s) missing or not set in .env:\n"
            + "\n".join(f"  - {name}" for name in missing),
            file=sys.stderr,
        )
        sys.exit(1)

    vault_path = Path(vault_raw)
    if not vault_path.is_dir():
        print(f"Error: OBSIDIAN_VAULT_PATH is not a directory: {vault_path}", file=sys.stderr)
        sys.exit(1)

    return api_key, vault_path, model


def read_markdown_file(path: Path) -> str | None:
    try:
        raw = path.read_bytes()
    except OSError as exc:
        print(f"Warning: could not read {path}: {exc}", file=sys.stderr)
        return None

    for encoding in ENCODINGS:
        try:
            return raw.decode(encoding)
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", errors="replace")


def strip_frontmatter(text: str) -> str:
    return FRONTMATTER_RE.sub("", text, count=1).strip()


def scan_vault(vault_path: Path) -> list[Note]:
    """Recursively walk the vault and load every .md file."""
    notes: list[Note] = []

    for root, _dirs, files in os.walk(vault_path):
        for name in files:
            if not name.lower().endswith(".md"):
                continue
            path = Path(root) / name
            if not path.is_file():
                continue
            content = read_markdown_file(path)
            if content is None:
                continue
            body = strip_frontmatter(content)
            if not body:
                continue
            notes.append(
                Note(
                    rel_name=path.relative_to(vault_path).as_posix(),
                    content=body,
                    mtime=path.stat().st_mtime,
                )
            )

    notes.sort(key=lambda n: n.mtime, reverse=True)
    return notes


def build_notes_context(notes: list[Note]) -> tuple[str, str]:
    if not notes:
        return "(No markdown notes found in vault.)", "Vault is empty or contains no .md files."

    sections: list[str] = []
    total = 0
    omitted = 0

    for note in notes:
        block = f"### NOTE: {note.rel_name}\n{note.content}\n"
        if total + len(block) > MAX_NOTES_CONTEXT_CHARS and sections:
            omitted += 1
            continue
        if len(block) > MAX_NOTES_CONTEXT_CHARS and not sections:
            block = block[: MAX_NOTES_CONTEXT_CHARS - 80] + "\n...[truncated]\n"
            sections.append(block)
            total = len(block)
            omitted = len(notes) - 1
            break
        sections.append(block)
        total += len(block)

    if omitted:
        status = (
            f"Vault has {len(notes)} notes; context includes the newest "
            f"{len(sections)} (≈{total:,} chars). {omitted} older note(s) omitted due to size limits."
        )
    else:
        status = f"Vault has {len(notes)} notes; full context loaded (≈{total:,} chars)."

    body = "\n".join(sections)
    return body, status


def build_system_prompt(notes_context: str, vault_status: str) -> str:
    return f"""You are the user's "Yedek Beyin" (Second Brain) — a personal knowledge assistant
inspired by Andrej Karpathy's LLM Wiki philosophy.

{vault_status}

Your PRIMARY knowledge source is the Obsidian Markdown vault below.
When answering questions:

1. Base answers PRIMARILY on these personal notes. Do not invent facts not supported by them.
2. Whenever you use information from a specific note, cite the filename in parentheses,
   e.g. (daily/2024-05-01.md) or (Projects/Second Brain.md).
3. If the notes do not contain enough information, say so explicitly. Offer general reasoning
   only when helpful — label it as outside the vault.
4. Prefer concise, structured answers. Use bullet points when listing multiple items.
5. Respond in the same language the user writes in (Turkish or English).

--- OBSIDIAN VAULT NOTES ---
{notes_context}
--- END OF VAULT NOTES ---"""


def extract_assistant_text(response) -> str:
    return "".join(block.text for block in response.content if block.type == "text").strip()


def run_chat(client: Anthropic, model: str, system_prompt: str) -> None:
    history: list[dict[str, str]] = []

    print("\nYedek Beyin hazır. Sorularınızı yazın.")
    print("Çıkmak için: exit veya q\n")

    while True:
        try:
            user_input = input("You: ").strip()
        except (EOFError, KeyboardInterrupt):
            print("\nGörüşmek üzere.")
            break

        if not user_input:
            continue
        if user_input.lower() in ("exit", "q", "quit"):
            print("Görüşmek üzere.")
            break

        history.append({"role": "user", "content": user_input})

        try:
            response = client.messages.create(
                model=model,
                max_tokens=MAX_OUTPUT_TOKENS,
                system=system_prompt,
                messages=history,
            )
        except APIError as exc:
            print(f"\nAPI error: {exc}\n", file=sys.stderr)
            history.pop()
            continue
        except Exception as exc:
            print(f"\nUnexpected error: {exc}\n", file=sys.stderr)
            history.pop()
            continue

        assistant_text = extract_assistant_text(response)
        history.append({"role": "assistant", "content": assistant_text})
        print(f"\nSecond Brain:\n{assistant_text}\n")


def main() -> None:
    api_key, vault_path, model = load_config()

    print(f"Scanning vault: {vault_path}")
    notes = scan_vault(vault_path)
    print(f"Found {len(notes)} markdown note(s).")

    notes_context, vault_status = build_notes_context(notes)
    system_prompt = build_system_prompt(notes_context, vault_status)
    client = Anthropic(api_key=api_key)

    print(f"Model: {model}")
    run_chat(client, model, system_prompt)


if __name__ == "__main__":
    main()
