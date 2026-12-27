# Dependency Time Machine

**Your lockfile diff is lying by omission.** A 4,000-line `package-lock.json` change hides the one line that matters: a hash that changed for the *same* version, a typosquat that slipped in transitively, an install script that appeared in a patch bump, a package that quietly moved off the registry to a git URL.

Dependency Time Machine replays two lockfile snapshots and answers one question with proof: **is this dependency change safe to merge?**

```bash
pip install lockfile-time-machine
dependency-time-machine old/package-lock.json new/package-lock.json
dependency-time-machine old.lock new.lock --format html -o report.html
dependency-time-machine old.lock new.lock --fail-on high --min-score 70   # CI gate
```

## What it catches

| Code | Severity | Signal |
|---|---|---|
| DT001 | critical | **Integrity hash changed for the same version** — tampering or registry re-publish |
| DT002 | critical | Same version, source moved registry → git/url/local |
| DT007 | critical | New package 1 edit from a popular name (`reqeusts`) — typosquat |
| DT003 | high | New/added **install script** |
| DT004 | high | Package from git/url/local source, not the registry |
| DT008/DT010 | high | Major upgrade, or 3+ majors jumped at once |
| DT009 | high | Downgrade (may reintroduce CVEs) |
| DT011 | high/medium | Transitive explosion: 8+/20+ new packages in one change |
| DT005 | medium | Integrity hash missing or disappeared |
| DT006 | medium | Moved to / added a prerelease |

Every change gets a **risk score 0–100 with reasons** (0.x minor bumps count as major, per semver), and the whole diff gets a **supply-chain score + grade A–F** with diminishing penalties, so one critical finding can't hide behind fifty clean patch bumps.

## Supported lockfiles

`package-lock.json` (v1–v3) · `yarn.lock` · `pnpm-lock.yaml` · `Pipfile.lock` · `poetry.lock` · `uv.lock` · `Cargo.lock` · `go.sum` · `Gemfile.lock` · `composer.lock` · pinned `requirements.txt`

Cross-ecosystem diffs work too — compare a `requirements.txt` against a `poetry.lock`.

## Timeline mode

Pass 3+ snapshots to replay history; the headline score is first → last, with per-step scores in JSON:

```bash
dependency-time-machine jan.lock feb.lock mar.lock --format json
```

## Output & CI

Table, JSON, Markdown (paste into a PR), or a self-contained HTML report (no JS, no external assets, everything escaped). Exit codes: `0` pass, `1` gate failed (`--fail-on` / `--min-score`), `2` error. Zero dependencies, Python ≥ 3.10, fully offline — it never executes package code and never touches the network.

## Demo

```bash
dependency-time-machine examples/old/package-lock.json examples/new/package-lock.json
# -> DT001 lodash hash tampered, DT007 reqeusts typosquat + install script, react major jump
```

MIT © Manas Jena. Built because reviewing lockfile diffs by eye does not scale, and supply-chain attacks live exactly where nobody looks.
