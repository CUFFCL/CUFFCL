# Profile maintenance

Everything on the profile is generated. Edit the inputs, not the output.

| What | Where |
| --- | --- |
| Tagline, stack, focus areas, project descriptions | `data/profile.json` |
| Collected statistics (aggregates only) | `data/stats.json`, written by `scripts/collect.py` |
| SVG assets and `README.md` | written by `scripts/render.py` |
| Brand icons (Simple Icons, CC0) and language colors (Linguist, MIT) | `data/icons.json`, `data/linguist-colors.json` |

## Refresh

`.github/workflows/profile.yml` runs every six hours, on manual dispatch and when the
scripts or `data/profile.json` change. It commits only when a file actually changed.

Without a token it runs in **public mode**: the contribution calendar, streaks and
featured projects refresh, and private totals and languages keep their last values.

For **full mode**, add a repository secret named `STATS_TOKEN` with a fine-grained
personal access token:

- Resource owner: your account. Repository access: all repositories.
- Repository permissions, all read-only: Metadata, Contents, Pull requests.
- Use a short expiry and renew it. The token never leaves the Actions runner.

## Privacy rules built into the scripts

- No repository names of private repositories are written to disk, logs or images.
  In full mode the private names are used as a deny list, and the render step
  refuses to write if one appears in any output.
- Output containing an email-like string is rejected.
- If a section fails or hits a rate limit, its previous value is kept.

## Run locally

```bash
python scripts/collect.py   # uses STATS_TOKEN, GITHUB_TOKEN or `gh auth token`
python scripts/render.py
```

## Backup

The README as it was before the redesign is kept at tag `backup/profile-2026-11-28`.
