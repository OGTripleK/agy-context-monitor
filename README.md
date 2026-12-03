# agy-context-monitor

A live **Context Monitor** side panel plugin for the **Antigravity Desktop** app.

Inspired by `agy /context` and [dimitr-io/antigravity-desktop-context](https://github.com/dimitr-io/antigravity-desktop-context), this plugin reads the exact token accounting recorded by Antigravity in each conversation's SQLite database (`~/.gemini/antigravity/conversations/<id>.db`, opened read-only) — costing **zero tokens per refresh** — and adds compaction budget tracking, turn-by-turn growth visualization, and interactive category cross-highlighting.

## Features

- **Exact Token Breakdown**: Reads Antigravity's native `TopLevelTokenGroup` accounting (`User messages`, `Agent responses`, `Tool calls`, `System prompt`, `System tools`, `System overhead`, `Rules`, `Skills`, `Subagents`, `Workflows`, `Plugins`, `MCP tools`, `Free space`, and `Checkpoint buffer`).
- **Compaction Budget Tracking**: Displays both the model's native context window (fetched live from Antigravity's `GetAvailableModels` catalog) and the per-request auto-compaction budget (`request_budget_tokens`) with a health status pill (`Healthy` / `Approaching compaction` / `At compaction budget` / `Near window limit`).
- **Context Growth Sparkline**: Plots token usage across turns in the conversation and marks compaction events.
- **Interactive 10×10 Usage Grid**: Each dot represents 1% of the context window. Hovering any category row or dot highlights its matching share across the panel.
- **Checkpoints & Files in Context**: Collapsible sections showing active/summarized checkpoints, knowledge files, artifact files, skill files, and auto-loaded system directories (`.agents/`, `~/.gemini/`).
- **Standalone CLI & Bundled Skill**: Run `context_parser.py` directly from the terminal or via the included `context-usage` skill.

## Installation

Requires **Antigravity Desktop (2.0+)** and **Python 3** on your `PATH` (`python3`, `python`, or `py`).

1. Copy or clone this folder into your Antigravity plugins directory:

   **macOS / Linux:**
   ```bash
   cp -r agy-context-monitor ~/.gemini/config/plugins/agy-context-monitor
   ```

   **Windows (PowerShell):**
   ```powershell
   Copy-Item -Recurse agy-context-monitor "$HOME\.gemini\config\plugins\agy-context-monitor"
   ```

2. Restart Antigravity Desktop, open **Customizations → Installed**, and enable **Context Monitor**.
3. Open any conversation and open **Context Monitor** in the right-side auxiliary panel.

## Project Structure

```
agy-context-monitor/
├── plugin.json                            # Antigravity plugin manifest
├── assets/
│   └── logo.svg                           # Plugin icon
├── sidecars/
│   └── context-monitor/
│       ├── sidecar.json                   # Registers AUX_PANE web UI sidecar
│       ├── package.json                   # ESM module config
│       ├── main.mjs                       # Node.js sidecar backend + WAL-aware cache
│       ├── context_parser.py              # Zero-dependency SQLite + protobuf parser
│       └── index.html                     # Self-contained side panel UI
├── skills/
│   └── context-usage/
│       └── SKILL.md                       # Optional agent skill for CLI inspection
└── tests/
    └── test_context_parser.py             # End-to-end parser unit tests
```

## CLI Usage & Testing

Run the parser standalone on the most recent desktop conversation or a specific `.db`:

```bash
python3 sidecars/context-monitor/context_parser.py
python3 sidecars/context-monitor/context_parser.py --db ~/.gemini/antigravity/conversations/<uuid>.db --json
```

Run the test suite (Python standard library only):

```bash
python3 -m unittest discover tests -v
```
