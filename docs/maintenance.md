# Profile maintenance

Everything on the profile is generated. Edit the inputs, not the output.

| What | Where |
| --- | --- |
| Stack badges | `data/profile.json` |
| Statistics (aggregates only) | `data/stats.json`, written by `scripts/collect.py` |
| SVGs and `README.md` | written by `scripts/render.py` |
| Icons (Simple Icons, CC0) and language colors (Linguist, MIT) | `data/icons.json`, `data/linguist-colors.json` |

## Refresh

`.github/workflows/profile.yml` runs every six hours, on manual dispatch and when the
scripts or `data/profile.json` change. It uses only the built-in `GITHUB_TOKEN`
(`contents: write` on this repository) and commits only when a file changed.

That public mode refreshes the contribution calendar and streaks. Commits, pull
requests, repositories and languages include private work, which the built-in token
cannot see, so they keep the value from the last local run and the cards show that date.

To refresh everything, run locally while signed in with `gh`:

```bash
python scripts/collect.py && python scripts/render.py
git add -A data assets README.md && git commit -m "Refresh profile statistics" && git push
```

No personal access token is stored in the repository or its secrets.

## Privacy rules built into the scripts

- Private repository names are never written to disk, logs or images. In a local full
  run they are used as a deny list, and the render step refuses to write if one appears.
- Output containing an email-like string is rejected.
- If a section fails or hits a rate limit, its previous value is kept.

## Backup

The README as it was before the first redesign is kept at tag `backup/profile-2026-11-28`.
