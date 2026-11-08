# calendar

A Soul Block that stores events and answers questions about them. It is written in **plain JavaScript** and speaks the Reaper protocol directly, with no SDK and no dependencies, to show that blocks don't have to be Python. It needs Node 18 or newer.

| | |
|---|---|
| `add_event(title, start, end?)` | → the stored event `{"id", "title", "start", "end"}`, and emits `event_added` |
| `list_events(start, end)` | → events that start in `[start, end)`, earliest first |
| `remove_event(id)` | → the removed event, or error 1000 if there's no such id |
| event `event_added` | `{"id", "title", "start"}` |

Times you pass in may leave out the offset (`2026-11-09T10:00` means local time). Times it returns always include one (`2026-11-09T10:00:00-08:00`).

Events are saved in `events.json` in the block's data folder (`~/.reaper/data/calendar/`, given to it as `REAPER_DATA_DIR`). It writes a temporary file first and then renames it, so a crash can't leave a half-written file. It never writes into its own folder. That needs `filesystem = ["data"]` in its manifest, and nothing else.

## Try it

With Reaper:

```bash
reaper call calendar add_event title="Exam 3" start=2026-11-09T10:00
reaper call calendar list_events start=2026-11-09T00:00 end=2026-11-10T00:00
```

By hand, from this folder:

```bash
echo '{"jsonrpc":"2.0","id":1,"method":"initialize","params":{"spec":"0"}}
{"jsonrpc":"2.0","id":2,"method":"add_event","params":{"title":"Exam 3","start":"2026-11-09T10:00"}}' | node main.js
```

(Run by hand, it stores events in `./data/`, which git ignores.)
