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

## Requirements

- **Antigravity Desktop (2.0+)**
- **Python 3** on your `PATH` (`python3`, `python`, or `py`)

## Installation

### One-Line Install (from GitHub)

**Windows (PowerShell):**
```powershell
irm https://raw.githubusercontent.com/OGTripleK/agy-context-monitor/main/install.ps1 | iex
```

**macOS / Linux:**
```bash
curl -fsSL https://raw.githubusercontent.com/OGTripleK/agy-context-monitor/main/install.sh | bash
```

### Install from a Local Checkout

Clone the repository and run the install script:

**Windows (PowerShell):**
```powershell
git clone https://github.com/OGTripleK/agy-context-monitor.git
cd agy-context-monitor
.\install.ps1          # Copy into $HOME\.gemini\config\plugins\agy-context-monitor
.\install.ps1 -Link    # Or create a directory junction for live development
```

**macOS / Linux:**
```bash
git clone https://github.com/OGTripleK/agy-context-monitor.git
cd agy-context-monitor
./install.sh            # Copy into ~/.gemini/config/plugins/agy-context-monitor
./install.sh --symlink  # Or create a symlink for live development
```

### Enable in Antigravity Desktop

1. Restart **Antigravity Desktop**.
2. Open **Customizations → Installed** and turn on **Context Monitor**.
3. Open any conversation and open **Context Monitor** in the right-side auxiliary panel.

### Updating & Uninstalling

- **Update**: Re-run the one-line install command (or `git pull` + `.\install.ps1` / `./install.sh`), then toggle **Context Monitor** off and on in **Customizations → Installed**.
- **Uninstall**:
  - Windows: `.\install.ps1 -Uninstall`
  - macOS / Linux: `./install.sh --uninstall`

## How It Works

1. The side panel (`index.html`) reads the active `conversationId` and workspace URI from Antigravity's `window.sidecar` bridge and polls `/api/report` every 3 seconds while visible.
2. The Node.js sidecar (`main.mjs`) checks the modification time and size of the conversation's `.db` and `.db-wal` files; if unchanged, it serves the cached report immediately.
3. When changed, `context_parser.py` opens the database read-only (`?mode=ro`) and decodes the protobuf `steps` and `gen_metadata` tables with zero third-party dependencies.
4. On startup and every 10 minutes, `main.mjs` queries Antigravity's language server (`GetAvailableModels`) for live model display names and native context limits, falling back to a built-in table if unavailable.

## Project Structure

```
agy-context-monitor/
├── plugin.json                            # Antigravity plugin manifest
├── install.ps1                            # Windows PowerShell installer / uninstaller
├── install.sh                             # macOS / Linux installer / uninstaller
├── assets/
│   └── logo.svg                           # Plugin icon
├── sidecars/
│   └── context-monitor/
│       ├── sidecar.json                   # Registers AUX_PANE web UI sidecar
│       ├── package.json                   # ESM module config
│       ├── main.mjs                       # Node.js sidecar backend + WAL-aware cache
│       ├── context_parser.py              # Zero-dependency SQLite + protobuf parser
│       └── index.html                     # Self-contained side panel UI (?demo=1 supported)
├── skills/
│   └── context-usage/
│       └── SKILL.md                       # Bundled agent skill for CLI inspection
└── tests/
    └── test_context_parser.py             # End-to-end parser unit tests
```

## CLI Usage & Testing

Run the parser standalone on the most recent desktop conversation or any specific `.db`:

```bash
python3 sidecars/context-monitor/context_parser.py
python3 sidecars/context-monitor/context_parser.py --db ~/.gemini/antigravity/conversations/<uuid>.db --json
```

Preview the side panel UI in any browser using built-in sample data by opening `sidecars/context-monitor/index.html?demo=1`.

Run the unit test suite (Python standard library only):

```bash
python3 -m unittest discover tests -v
```
