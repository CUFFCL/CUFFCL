# Profile maintenance

| What | Where |
| --- | --- |
| Technology badges | `data/profile.json` -> `assets/badges/` (rendered by `scripts/render.py`) |
| Statistics images and `stats.json` | the `output` branch (written by `scripts/refresh.py`) |
| Brand icons (Simple Icons, CC0), language colors (Linguist, MIT) | `data/icons.json`, `data/linguist-colors.json` |

## How the statistics stay current without commits on main

`main` only changes when you edit the profile. The README loads the three statistics
images from `https://raw.githubusercontent.com/CUFFCL/CUFFCL/output/...`.

`.github/workflows/profile.yml` runs every six hours, by hand, and when the scripts or
`data/profile.json` change. It runs `scripts/refresh.py`, which:

1. loads the current `output` branch (the last good statistics),
2. collects new numbers with the built-in `GITHUB_TOKEN` (calendar and streaks; totals
   that include private work keep their last value),
3. renders the images, and
4. replaces the `output` branch with one new commit only if something changed.

The `output` branch therefore always has exactly one commit. No secrets are used.

## Refresh everything, including private totals

Run locally while signed in with `gh`:

```bash
python scripts/refresh.py            # collect, render and replace the output branch
python scripts/refresh.py --no-push  # preview in .output/ without publishing
```

## Privacy rules built into the scripts

- Private repository names never reach files, logs or images; in a local run they are
  used as a deny list, and rendering stops if one appears.
- Output containing an email-like string is rejected.
- A section that fails or hits a rate limit keeps its previous value.
