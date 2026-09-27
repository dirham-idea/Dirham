@AGENTS.md

<!-- Claude Code: AGENTS.md above is the single source of instructions. Add Claude-only notes below this line. -->

- `.claude/skills` → `.agents/skills` and `.claude/commands` → `.agents/commands` are symlinks. Run `/implement-issue <n>` to take an issue through to a PR, and `/review-pr <n>` to review a PR, fix small gaps on its branch, wait for CI, then merge and clean up.
