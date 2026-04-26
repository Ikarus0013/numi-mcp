#!/bin/bash
# Install Numi MCP skills into ~/.claude/skills/

set -e

SKILLS_DIR="$HOME/.claude/skills"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

echo "Installing Numi MCP skills..."

mkdir -p "$SKILLS_DIR/numi-channel-plan"
cp "$SCRIPT_DIR/skills/numi-channel-plan/SKILL.md" "$SKILLS_DIR/numi-channel-plan/SKILL.md"

echo ""
echo "✓ Skill installed: /numi-channel-plan"
echo ""
echo "Restart Claude Code, then run /numi-channel-plan in any conversation."
echo "The skill guides you through: ICP → Peec citation data → channel comparison → ranked recommendation."
