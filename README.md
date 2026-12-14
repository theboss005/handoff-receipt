# handoff-receipt

A read-only "handoff receipt" for multi-agent coding workflows.

When an implementer agent hands work to a reviewer agent, the receipt records which files changed and a SHA-256 fingerprint of their contents. Right before the reviewer gives a verdict, it checks the receipt again.

- **Catches files the implementer forgot to report.** It compares the agent's own "files changed" list against the real working tree.
- **Catches code that moved after review started.** This prevents a stale "pass" verdict on code that has since changed.
- **Version = file content.** The commit hash is shown for reference only. Committing unchanged content does not count as a new version.
- **Works with or without git.** In a git repository it diffs against a base commit (staged, unstaged, untracked, deleted, renamed). Outside git it hashes the files you name.
- **Never modifies your files.** It only reads them and writes the receipt JSON you ask for.

## Why

Agent self-reports and event payloads are not enough for an audit trail. While checking a multi-agent setup, I found that one agent framework's sub-task completion event always reported zero written files ([NousResearch/hermes-agent#119811](https://github.com/NousResearch/hermes-agent/pull/119811#issuecomment-7706052943)). Git plus content hashes give a check that does not depend on any single agent telling the truth.

## Usage

Requires Python 3.9+ and, for git mode, `git` on PATH. No third-party packages.

```bash
# Implementer, at handoff: record the changes since the commit the task started from
python handoff_receipt.py make /path/to/project --base <start-commit> --out receipts/task-impl.json

# Outside git: name the files
python handoff_receipt.py make /path/to/folder --files a.md b.md --out receipts/task-impl.json

# Reviewer, right before the verdict: same version? does the reported list match reality?
python handoff_receipt.py check receipts/task-impl.json --reported "src/a.py,src/b.py"
```

Exit codes: `0` same, `1` different (prints what changed), `2` usage error.

| Output line | Meaning |
|---|---|
| `판본 같음` (same version) | Contents match the receipt |
| `내용 바뀜 <file>` | That file's content changed (line-ending-only changes count) |
| `새로 바뀜 <file>` | A file changed after the receipt was made |
| `사라짐` / `다시 생김` | A file in the receipt is gone / a deleted file came back |
| `보고에 없음` / `실제로 안 바뀜` | Missing from the reported list / reported but not actually changed |

Output is in Korean because the tool was built for a Korean-speaking setup. The table above translates each line.

Ignored paths: `.git`, `__pycache__`, `node_modules`, `venv`/`.venv`, common cache folders, `desktop.ini`, `Thumbs.db`, `.DS_Store`, `*.pyc`, `*.pyo`, `*.tmp`. Add other generated files to `.gitignore`.

## Self-test

```bash
python selftest.py   # builds a throwaway repo in a temp folder; last line should read 통과 14/14 (14/14 passed)
```

## License

MIT
