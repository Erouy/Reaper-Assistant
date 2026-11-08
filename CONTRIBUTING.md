# Contributing to Reaper

Thanks for helping. Reaper is **proprietary** (see [LICENSE](LICENSE)), so a couple of things work differently from a typical open-source project.

## Before you start

| You are... | You need |
|---|---|
| A **tester** (using Reaper, reporting bugs) | A signed [Tester Agreement](legal/TESTER_AGREEMENT.md). Keep unreleased features private. |
| A **contributor** (code, docs, anything merged) | A signed [Contributor Agreement](legal/CONTRIBUTOR_AGREEMENT.md) **before your first PR is merged**. Fill in the signature block and send it to the Owner. |

Soul Blocks you write for yourself are **not** contributions. They stay yours under your own license (D13 in [docs/decisions.md](docs/decisions.md)).

## Reporting bugs and ideas

Open an issue and pick a template:
- **Bug report:** something is broken
- **Feature request:** an idea for Reaper itself
- **Soul Block request:** a program you'd like Reaper to harvest

Include the output of `reaper --version`.

## Setup

See **Install for testing** and **Development** in the [README](README.md). In short:

```bash
winget install astral-sh.uv        # or see https://docs.astral.sh/uv/
git clone https://github.com/Erouy/Reaper-Assistant.git
cd Reaper-Assistant
uv sync                            # dev tools
uv tool install --editable .       # the global `reaper` command
```

## Workflow

1. **One issue per PR.** If there's no issue yet, open one first.
2. **Branch name:** `issue-<number>-<short-name>`, e.g. `issue-12-python-sdk`. Branch from an up-to-date `main`.
3. **The PR description** starts with `Closes #<number>` and fills in the PR template.
4. **CI must be green** on Windows and Linux before merging.
5. **The Owner reviews and merges.** Don't merge your own PR.

## Tests

Every change in behavior comes with tests, **and with matching hand tests**.

Automated, run before you push:

```bash
uv run ruff format      # format
uv run ruff check       # lint
uv run pytest           # tests
```

**Hand tests:** for each automated test, add a step to the PR's *Hand tests* section that a reviewer can run themselves. Write it as two blocks: what to **type**, and what you should **see** (output and exit code). Write commands the way a tester would type them (`reaper ...`, not `uv run reaper ...`). Never mix commands and expected output in a table.

Example:

Type:
```bash
reaper --version
echo $?
```
You should see:
```
reaper 0.1.0
0
```

## Style

- Python 3.12+, formatted and linted by ruff (settings in `pyproject.toml`)
- Windows is a first-class platform (D10): no `fork`, POSIX signals, `/tmp`, or hard-coded `/` paths. Use `pathlib`.
- Big design choices go in [docs/decisions.md](docs/decisions.md) as a new `Dxx` entry.
- Commit messages: a short summary line, then details if needed. Mention the issue, e.g. `(#12)`.
