# Reaper-Assistant
[![CI](https://github.com/Erouy/Reaper-Assistant/actions/workflows/ci.yml/badge.svg)](https://github.com/Erouy/Reaper-Assistant/actions/workflows/ci.yml)

Reaper is a modular assistant. The Idea is that the assistant itself as a base package doesn't actually really have many functions. However, it can automatically interface with other applications and features created by others, and bridge those apps for one big functionality.
New here? See dev_path.md.

What
A assistant that can download other applications and automatically make them features useable by the assistant itself. These features can be something as simple as a calendar app, or something like an aim trainer for a fps game. The main idea is that any feature you add, can be added simply by linking a repo, and Reaper will make it a function of your modular assistant. It can also take 2 completely different features / programs and make them work together by creating features, or improving existing ones that utilize any available features.

Why
There are many assistants out there, but most feel rigid, or the modular ones are really only developed to suit a single users personal needs. Reaper is a modular assistant that can help anyone simply by curating the features one wishes to have available to them.

How
Reaper will run a local LLM that is intelligent enough to bridge features, run tests, and verify that the newly created feature runs as the user specified.


## Docs
- [dev_path.md](dev_path.md) - roadmap and where to start
- [CONTRIBUTING.md](CONTRIBUTING.md) - how to report bugs, branch, test, and open a PR
- [docs/vision.md](docs/vision.md) - what makes Reaper different, prior art, feasibility
- [docs/glossary.md](docs/glossary.md) - Soul Blocks, Harvest, Tethers, the Shroud
- [docs/architecture.md](docs/architecture.md) - how it fits together
- [docs/spec/](docs/spec/) - the Soul Block spec: [manifest](docs/spec/soul-manifest.md) and [protocol](docs/spec/protocol.md)
- [docs/python-sdk.md](docs/python-sdk.md) - writing a Soul Block in Python
- [docs/decisions.md](docs/decisions.md) - why things are the way they are
- [docs/hardware.md](docs/hardware.md) - local LLM and hardware notes
- [docs/organizations.md](docs/organizations.md) - endgame: company-managed assistants

## Install for testing
Until there's a real installer (#45), testers and developers both set up like this:

1. Install [uv](https://docs.astral.sh/uv/). On Windows: `winget install astral-sh.uv`. Then open a new terminal.
2. Clone this repo and, from inside it, run:
   ```
   uv tool install --editable .
   ```
3. Now `reaper` works from any folder:
   ```
   reaper --version
   ```

4. Point Reaper at the sample Soul Blocks and try them (until `reaper harvest` exists, #17):
   ```
   # PowerShell, from inside the repo
   $env:REAPER_BLOCK_PATH = "$PWD\blocks"
   # bash, from inside the repo
   export REAPER_BLOCK_PATH="$PWD/blocks"

   reaper list
   reaper info calendar
   reaper call clock now
   reaper call calendar add_event title="Exam 3" start=2026-11-09T10:00
   reaper call calendar list_events start=2026-11-09T00:00 end=2026-11-10T00:00
   ```
   The calendar block needs [Node.js](https://nodejs.org) 18 or newer. To make the setting permanent on Windows, run `setx REAPER_BLOCK_PATH "$PWD\blocks"` from inside the repo in PowerShell, then open a new terminal.

`--editable` means `reaper` always runs the code you have checked out, so switching branches or pulling changes takes effect immediately with no reinstall. (Adding a new dependency or command needs `uv tool install --editable . --reinstall`.) To remove it: `uv tool uninstall reaper`.

## Development
```
uv sync              # create .venv and install dev tools
uv run reaper --version
uv run pytest        # tests
uv run ruff check    # lint
uv run ruff format   # format
```

## License
Proprietary, all rights reserved. See [LICENSE](LICENSE). Soul Blocks written by others remain their authors' property under their own licenses. Testers and contributors: see [legal/](legal/).
