---
name: context-usage
description: Inspect exact token usage, compaction budget, checkpoints, and files currently in context for an Antigravity desktop or CLI conversation.
---

# Context Usage

Run the bundled `context_parser.py` script (located at `../../sidecars/context-monitor/context_parser.py` relative to this skill) to inspect a conversation's exact context window breakdown without consuming extra model tokens.

## Usage

```bash
# Most recently active Antigravity Desktop conversation
python3 <plugin-root>/sidecars/context-monitor/context_parser.py

# Specific conversation ID and workspace
python3 <plugin-root>/sidecars/context-monitor/context_parser.py \
  --conversation-id <uuid> \
  --workspace /path/to/workspace

# Structured JSON output (includes turn history & request budget)
python3 <plugin-root>/sidecars/context-monitor/context_parser.py --json
```
