# Contributing to Clean Buster

Thanks for helping! Clean Buster deletes files, so **safety comes before features**.

## Ground rules

1. **Never widen what can be deleted without a test.** Any change to `engine.py`, `rules.py` or
   `impact.py` needs a unit test in `tests/` showing it stays inside its folder and skips what it should.
2. **Junk rules must be truly disposable.** Only add a location if the owning app rebuilds it on its own
   and no user data (logins, history, saves, settings, downloads) lives there. Explain the effect in
   the rule's `IMPACT` entry.
3. **When unsure, rate it "Check first" or "Risky"**, never "Safe".
4. **No network calls, telemetry or auto-updates** inside the app.

## Setup

```powershell
python -m pip install -r requirements-dev.txt
python CleanBuster.pyw                      # run the app
python -m unittest discover -s tests -v     # run the tests
```

## Adding a junk location

In `cleanbuster/rules.py`, add a `dict(...)` to `RULES`:

```python
dict(id="myapp", name="MyApp cache", group=APPS,
     desc="Image and media cache.",
     paths=["%LOCALAPPDATA%\\MyApp\\Cache"]),
```

Then add an entry to `IMPACT` describing what the user will notice after cleaning.
Use `min_age_h` for folders where fresh files may still be in use, and `admin=True` for system locations.

## Improving impact ratings

`cleanbuster/impact.py` → `assess()` checks rules from most to least specific. Add a case
to `tests/test_engine.py` (`ImpactTests`) for every new rule.

## Pull requests

- Keep changes focused; describe what you tested (which Windows version, admin or not).
- Run the tests before opening the PR.
- By contributing you agree that your contribution is licensed under GPL-3.0.
