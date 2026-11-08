# Reaper for Organizations

> **Endgame idea, not scheduled.** Nothing here starts until the personal product works (Phase 7 done). This doc keeps the idea in view, so earlier design choices don't accidentally rule it out. Tracking epic: #61.

## The idea

A company writes down the functions it wants every employee's assistant to have: its internal tools, approved Soul Blocks, and standard Tethers. It then rolls that setup out to staff. Each employee gets Reaper preloaded with the company's setup, plus whatever personal blocks the company allows.

**Reaper is a consumer product first, and this doesn't change that.** The org tier is an *addition*: the same app, with an optional company layer on top. Revenue can come from both markets:

| | Consumers | Organizations |
|---|---|---|
| Who | Individuals curating their own assistant | Companies equipping their employees |
| Gets | The full product: harvest, tether, the Shroud | The same, plus org profiles, admin control, audit |
| Pays (ideas, see #65) | Free core and/or paid personal app / pro features | Paid org tier (per seat or per org) |

**Rule: org features must never make the consumer experience worse.** A personal user never needs an org profile, never sees org settings, and gives up nothing so that companies can be supported.

## Why companies would want it

| Selling point | Why it matters to a company |
|---|---|
| **Offline / local** | Company data never goes to an AI vendor. A big deal for legal, health, finance, defense, and anyone with strict data rules. |
| **Harvesting internal tools** | Companies are full of scripts, CLIs and internal programs that will never get a plugin or MCP server. Reaper can turn them into assistant features (Phase 5). |
| **Admin control** | The company decides which blocks are required, allowed or banned, and caps their permissions. |
| **Reviewable** | Adapters and Tethers are plain code (D6), with provenance and approval records (D8), so they can be audited. |

## How it would work (sketch)

```
 company admin                         employee machine
 ─────────────                         ────────────────
 profile.toml  ──signed──►  reaper join <profile>
   required blocks                       │
   allowed / banned blocks               ▼
   bundled tethers              Reaper with the org's layer
   permission caps                ┌──────────────────────┐
   policy (AI harvest? etc.)      │ org layer (locked)   │
                                  │ user layer (personal)│
 private block source  ◄──────────┤ audit log (local)    │
 (company git / registry)         └──────────────────────┘
```

- **Org profile** (`profile.toml`, working name): one file describing the company setup. Spec in #62.
- **Layers:** the org layer is locked. The user layer adds personal blocks and tethers within the org's rules.
- **Deployment:** enroll a machine, pull blocks from a private source, verify signatures, receive updates (#63).
- **Audit:** a local log of what was harvested, approved and run. Any reporting back to the company is opt-in and minimal (#64).

## Design rules to keep in mind now

These are cheap to respect today and expensive to retrofit later:

1. **Config should layer.** Load settings as *defaults → org → user* rather than from a single file. Relevant to #16 (home folder) and #19 (permissions).
2. **Permissions need a "cap" concept.** Something above the user may set the maximum a block can be granted (#19).
3. **Block sources should be pluggable.** Not only public GitHub URLs, but also a private git server or registry (#17, #52).
4. **Keep provenance and approvals structured.** They become the audit log later (`approvals.toml`, #41).
5. **Don't assume a GPU.** Many work laptops have none. Keep the LLM behind an interface (D7) so an on-prem company model server or a small CPU model can be plugged in.

## Open questions (business, see #65)

- Who buys first: small teams, IT departments, or regulated industries?
- Pricing: per seat, per org, or a one-time license plus support?
- Open-core (free personal, paid org) vs. a separate org edition. Ties into licensing (#55).
- Third-party Soul Blocks inside a company profile still keep their own licenses (D13). What does that mean for a company bundling them?
- Competitors: Microsoft Copilot / Copilot Studio, Glean, Moveworks, self-hosted agent platforms. Reaper's angle is offline, harvesting tools that don't opt in, and admin-reviewable code.

## Name ideas *(working name: "org profile")*

In keeping with the theme: **Coven** (a group of people sharing one setup), **Grimoire** (the company's book of blocks and tethers), **Covenant** (the agreed rules). For example, `reaper join` could become `reaper covenant join`. Decide this when #62 starts.
