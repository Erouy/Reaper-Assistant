Closes #

## What
<!-- What changed and why, in a few bullets. -->

## Hand tests
<!--
One per automated test. Write each as a "Type" block and a "You should see" block.
Write commands the way a tester types them (reaper ..., not uv run reaper ...).
Docs-only PR? Write "Docs-only, so there are no tests or hand tests."
-->

**1. Mirrors `test_...`**

Type:
```bash

echo $?
```
You should see:
```

0
```

## Checklist
- [ ] One issue, and `Closes #` above is filled in
- [ ] `uv run ruff format`, `uv run ruff check` and `uv run pytest` pass locally
- [ ] Every new or changed test has a hand test above, and I ran them
- [ ] Docs updated if behavior or design changed (`docs/`, `decisions.md`, `dev_path.md`)
- [ ] Contributor Agreement signed (outside contributors only)
