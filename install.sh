#!/usr/bin/env bash
# Install, update, or uninstall the Antigravity Desktop Context Monitor plugin.
#
# Usage:
#   ./install.sh              # Copy from local checkout (or clone from GitHub if run standalone)
#   ./install.sh --symlink    # Symlink local checkout for live development
#   ./install.sh --uninstall  # Remove the installed plugin

set -euo pipefail

PLUGIN_NAME="agy-context-monitor"
REPO_URL="https://github.com/OGTripleK/agy-context-monitor.git"
PLUGINS_DIR="${ANTIGRAVITY_GEMINI_DIR:-$HOME/.gemini}/config/plugins"
TARGET_DIR="$PLUGINS_DIR/$PLUGIN_NAME"

SYMLINK=0
UNINSTALL=0

for arg in "$@"; do
  case "$arg" in
    --symlink|-s)   SYMLINK=1 ;;
    --uninstall|-u) UNINSTALL=1 ;;
    -h|--help)
      sed -n '2,8p' "$0" | sed 's/^# \{0,1\}//'
      exit 0
      ;;
    *)
      echo "Unknown option: $arg" >&2
      exit 1
      ;;
  esac
done

if [[ "$UNINSTALL" -eq 1 ]]; then
  if [[ -L "$TARGET_DIR" || -d "$TARGET_DIR" ]]; then
    rm -rf "$TARGET_DIR"
    echo "Removed $TARGET_DIR"
    echo "Restart Antigravity Desktop to finish uninstalling."
  else
    echo "Plugin is not installed at $TARGET_DIR"
  fi
  exit 0
fi

# Check for Python 3
PY_VER=""
for cmd in python3 python; do
  if command -v "$cmd" >/dev/null 2>&1; then
    v="$("$cmd" --version 2>&1 || true)"
    if [[ "$v" == Python\ 3.* ]]; then
      PY_VER="$v"
      break
    fi
  fi
done
if [[ -n "$PY_VER" ]]; then
  echo "Detected $PY_VER"
else
  echo "Warning: Python 3 not found on PATH. The plugin requires Python 3." >&2
fi

mkdir -p "$PLUGINS_DIR"

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]:-$0}")" 2>/dev/null && pwd || pwd)"

if [[ -f "$SCRIPT_DIR/plugin.json" ]]; then
  rm -rf "$TARGET_DIR"
  if [[ "$SYMLINK" -eq 1 ]]; then
    ln -s "$SCRIPT_DIR" "$TARGET_DIR"
    echo "Linked $TARGET_DIR -> $SCRIPT_DIR"
  else
    mkdir -p "$TARGET_DIR"
    tar -C "$SCRIPT_DIR" \
      --exclude='.git' \
      --exclude='__pycache__' \
      --exclude='.data' \
      --exclude='agy-context-monitor.zip' \
      -cf - . | tar -C "$TARGET_DIR" -xf -
    echo "Installed to $TARGET_DIR"
  fi
else
  if ! command -v git >/dev/null 2>&1; then
    echo "Error: git is required for remote installation." >&2
    exit 1
  fi
  if [[ -d "$TARGET_DIR/.git" ]]; then
    echo "Updating existing installation in $TARGET_DIR..."
    git -C "$TARGET_DIR" pull --ff-only
  else
    rm -rf "$TARGET_DIR"
    echo "Cloning $REPO_URL into $TARGET_DIR..."
    git clone "$REPO_URL" "$TARGET_DIR"
  fi
  echo "Installed to $TARGET_DIR"
fi

echo ""
echo "Next steps:"
echo "  1. Restart Antigravity Desktop."
echo "  2. Open Customizations -> Installed and enable 'Context Monitor'."
echo "  3. Open any conversation and open 'Context Monitor' in the right-side panel."
