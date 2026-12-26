# Contributing

Thanks for considering a contribution!

## Before you open a pull request

1. Keep runtime dependencies at **zero** (Python 3.11+ standard library only).
2. Run the local checks:
   ```bash
   python3 scripts/scan_secrets.py .
   python3 -m unittest discover -s tests -v
   python3 -m bench run --mode offline --limit 3 --sample-rate 16000 --out-dir /tmp/bench-smoke
   ```
3. Do not commit: API keys, `.env` files, personal emails/phone numbers,
   unpublished audio, or generated reports (`reports/` is git-ignored).

## Adding test sentences

- Edit `bench/data/sentences.ko.json`.
- Keep `id` unique and lowercase (`^[a-z0-9][a-z0-9_-]{1,39}$`).
- Use one of the categories: `numbers`, `dates`, `loanwords`, `honorifics`, `long`.
- Fill in `focus` with what a listener should pay attention to.
- Never put real personal data (a real phone number, address or name) in a
  test sentence. Synthetic placeholders only.
- Run `python3 -m bench validate`.

## Pull request checklist

- [ ] Tests pass (`python3 -m unittest discover -s tests -v`).
- [ ] `python3 scripts/scan_secrets.py .` reports `clean`.
- [ ] Behavior changes are described in `CHANGELOG.md`.
- [ ] No change turns the offline mock into anything that could be mistaken
      for a real Cartesia measurement (the `simulated` / `OFFLINE MOCK` labels
      must stay).

## Commit messages

Short, imperative subject lines, e.g. `feat: add reply latency column`,
`fix: handle empty SSE stream`, `docs: explain RTF definition`.
