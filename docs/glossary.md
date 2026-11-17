# Glossary

Reaper's vocabulary. Names marked *(working name)* are not final yet. Core names were finalized in #5 (D14, D15).

| Term | Meaning |
|---|---|
| **Reaper** | The assistant core. By itself it has very few features. It loads, runs, and connects Soul Blocks. |
| **Soul Block** | A program turned into a feature Reaper can use: a clock, a calendar, an aim trainer. The *program* can be anyone's. The *Soul Block* is what Reaper makes from it, locally, in the user's own assistant. It is described by a `soul.toml` manifest and packaged so it works in any Reaper (D16). |
| **Native block** | A Soul Block written to speak the Reaper protocol directly (usually using the SDK). |
| **Wrapped block** | A program that knows nothing about Reaper, plus an **adapter** that translates between it and the Reaper protocol. In Phase 5, the LLM writes adapters. |
| **Adapter** | The glue code inside a wrapped block. For example, it turns `list_events(start, end)` into `mycal.exe --from ... --to ...` and parses the output. |
| **Manifest** (`soul.toml`) | The file that describes a block: name, how to run it, its actions, events, and permissions. |
| **Action** | Something a block can do when asked: `calendar.add_event`. Request → response. |
| **Event** | Something a block announces on its own: `clock.minute`, `calendar.event_added`. |
| **Harvest** | Turning a program into a Soul Block. The source can be a git repo (`reaper harvest https://github.com/friend/clock`) or a local folder (`reaper harvest C:\Code\my-timer`) (D17). Later this also includes the AI generating an adapter for it. |
| **Release** | Uninstalling a Soul Block: `reaper release <block>`. The opposite of Harvest. Alias: `uninstall`. |
| **Wake / Rest** | Starting and stopping the background daemon that runs Tethers: `reaper wake`, `reaper rest`. While it runs, Reaper is *awake*. Aliases: `start`, `stop`. |
| **Starter blocks** | Pre-made, well-tested Soul Blocks for people who'd rather download a block than have their assistant make one, and for testing (#69). Anyone can contribute their own. |
| **The Workshop** | *(working name)* A website for sharing Soul Blocks, like Steam Workshop. Users upload blocks they made (opt-in) and download other people's (#52). |
| **The Crypt** | The folder where harvested blocks live: `~/.reaper/crypt/`. |
| **Tether** | A link between blocks: *when* something happens in one (an event or a schedule), *do* something with others. A small Starlark file (D18). Example: "on `clock.minute`, check `calendar` for events in 10 min, then `notify.send`." |
| **Tether checker** | Checks a tether against the `soul.toml` of every block it loads, before the tether can be approved or run: unknown blocks or actions, wrong argument types, missing arguments. In Phase 6 its errors feed the LLM's repair loop (D18, #84). |
| **The Shroud** | The whole web of Soul Blocks and the Tethers between them. `reaper shroud` draws it. |
| **Org profile** | *(working name)* A company's definition of what its employees' Reaper includes: required, allowed and banned blocks, bundled tethers, permission caps. Endgame feature, see `organizations.md`. |
| **Provenance** | Who or what produced a block or tether: human author, or model + prompt version + date. |

## Name candidates for the links and the web

You asked for themed names for the "threads between features" idea:

- **Tether** / **the Shroud** *(chosen, D14)*. A soul tethered to something is an existing piece of folklore, and a shroud is woven cloth, so a web made of tethers fits. Both are short, which matters because they become CLI commands (`reaper tether ...`, `reaper shroud`).
- **Soul Thread** / **the Weave**. The most literal match to "threads." The downside is that "thread" already means something in programming (concurrency), which gets confusing in code.
- **Pact** / **the Covenant**. Pacts are agreements you approve, which matches the human-review step. More dramatic, less obviously "a link."
- **Binding** / **the Veil**. Neutral and clear, with less character.
- **Rite** / **the Ritual**. A tether as a ritual you perform. Fun, but a little vague.

## CLI verbs

Themed names are the official ones, shown in `--help` and the docs. Plain aliases also work but stay hidden from help, so people who guess the usual word aren't stuck (D15).

| Command | Does | Hidden alias |
|---|---|---|
| `reaper harvest <url>` | Install a Soul Block | `install` |
| `reaper release <block>` | Uninstall a Soul Block | `uninstall` |
| `reaper wake` | Start the background daemon | `start` |
| `reaper rest` | Stop the background daemon | `stop` |
| `reaper tether ...` | Create or manage a Tether | |
| `reaper shroud` | Show the web of blocks and tethers | |
