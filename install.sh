#!/usr/bin/env bash
# evidence-first-claude installer
#
#   ./install.sh                 Core skills and agents -> ~/.claude (symlinks, so `git pull` updates them)
#   ./install.sh init <project>  Copy CLAUDE.md, harness.toml, hooks, claim_check into a project
#   ./install.sh packs           Register this repo as a plugin marketplace (then install packs per project)
#   ./install.sh uninstall       Remove the core symlinks
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
CLAUDE_HOME="${CLAUDE_HOME:-$HOME/.claude}"

link_core() {
  mkdir -p "$CLAUDE_HOME/skills" "$CLAUDE_HOME/agents"
  for dir in "$HERE"/core/skills/*/; do
    name="$(basename "$dir")"
    target="$CLAUDE_HOME/skills/$name"
    if [ -e "$target" ] && [ ! -L "$target" ]; then
      echo "skip $name: $target exists and is not a link (rename yours or remove it)"
      continue
    fi
    ln -sfn "${dir%/}" "$target"
    echo "linked skill  /$name"
  done
  for file in "$HERE"/core/agents/*.md; do
    ln -sfn "$file" "$CLAUDE_HOME/agents/$(basename "$file")"
    echo "linked agent  $(basename "$file" .md)"
  done
}

init_project() {
  project="${1:?usage: ./install.sh init <project-dir>}"
  mkdir -p "$project/.claude/hooks" "$project/.claude/tools" "$project/docs/spec" "$project/results" "$project/reports"
  [ -e "$project/CLAUDE.md" ] || cp "$HERE/templates/CLAUDE.md" "$project/CLAUDE.md"
  [ -e "$project/harness.toml" ] || cp "$HERE/templates/harness.toml" "$project/harness.toml"
  if [ -e "$project/.claude/settings.json" ]; then
    echo "keep existing .claude/settings.json; merge hooks from templates/settings.json by hand"
  else
    cp "$HERE/templates/settings.json" "$project/.claude/settings.json"
  fi
  cp "$HERE"/templates/hooks/*.py "$project/.claude/hooks/"
  cp "$HERE/tools/claim_check.py" "$project/.claude/tools/"
  echo "initialized $project"
  echo "next: edit CLAUDE.md and harness.toml, then start claude in $project"
}

register_packs() {
  claude plugin marketplace add "$HERE"
  echo "install a pack per project, e.g.: claude plugin install data-analysis@evidence-first-packs --scope project"
}

uninstall() {
  for dir in "$HERE"/core/skills/*/; do
    target="$CLAUDE_HOME/skills/$(basename "$dir")"
    [ -L "$target" ] && rm "$target" && echo "removed $target"
  done
  for file in "$HERE"/core/agents/*.md; do
    target="$CLAUDE_HOME/agents/$(basename "$file")"
    [ -L "$target" ] && rm "$target" && echo "removed $target"
  done
}

case "${1:-core}" in
  core) link_core ;;
  init) init_project "${2:-}" ;;
  packs) register_packs ;;
  uninstall) uninstall ;;
  *) echo "usage: ./install.sh [core|init <project>|packs|uninstall]"; exit 1 ;;
esac
