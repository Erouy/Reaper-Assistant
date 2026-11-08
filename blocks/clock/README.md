# clock

A Soul Block that tells the time, runs simple timers, and announces each new minute. Written in Python with `reaper_sdk` ([docs/python-sdk.md](../../docs/python-sdk.md)). It needs no permissions and stores no data.

| | |
|---|---|
| `now` | → `{"time": "2026-11-08T14:03:12-08:00", "timezone": "Pacific Standard Time", "weekday": "Sunday"}` |
| `timer(seconds)` | Waits 0 to 3600 s, then → `{"seconds": 5, "started": "...", "finished": "..."}` |
| event `minute` | `{"time": "2026-11-08T14:04:00-08:00"}` at the start of every minute |

The `minute` event is what Tethers will use for reminders (Phase 3). It only fires while the block is running. Today that's just for the length of one `reaper call`; with the daemon (#28) it will be all the time.

## Try it

With Reaper:

```bash
reaper call clock now
reaper call clock timer seconds=2
```

By hand, from this folder (any Python that has `reaper_sdk`, e.g. `uv run python` from the repo):

```bash
echo '{"jsonrpc":"2.0","id":1,"method":"initialize","params":{"spec":"0"}}
{"jsonrpc":"2.0","id":2,"method":"now","params":{}}' | uv run python main.py
```
