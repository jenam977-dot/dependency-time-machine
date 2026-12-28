# Dependency Time Machine

**Your lockfile diff is lying by omission.** A 4,000-line `package-lock.json` change hides the one line that matters: a hash that changed for the *same* version, a typosquat that slipped in transitively, an install script that appeared in a patch bump, a package that quietly moved off the registry to a git URL.

Dependency Time Machine replays two lockfile snapshots and answers one question with proof: **is this dependency change safe to merge?**

As a GitHub Action:

```yaml
- uses: actions/checkout@v4
- uses: jenam977-dot/dependency-time-machine@v0.2.0
  with:
    old: old/package-lock.json
    new: package-lock.json
    fail-on: high
```

Or directly:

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

Sample output (trimmed):

```text
Supply-chain score: 0/100 (F)  packages 2 -> 3  +1 -0 changed 1 (major 1)

FINDINGS
[CRITICAL] DT001 lodash: Integrity hash changed for same version 4.17.20 — possible tampering or registry re-publish. Fix: Verify against registry provenance; do not merge until explained.
[CRITICAL] DT007 reqeusts: Name is 2 edit(s) from popular 'requests' — possible typosquat. Fix: Confirm exact intended package name.
[HIGH] DT003 reqeusts: New package runs an install script. Fix: Review script; consider ignore-scripts.
[HIGH] DT004 reqeusts: New package from url source, not registry. Fix: Use registry release with integrity hash.
[HIGH] DT008 react: Major upgrade 17.0.2 → 19.0.0. Fix: Read changelog; run full test suite.
```

```bash
dependency-time-machine examples/old/package-lock.json examples/new/package-lock.json
# -> DT001 lodash hash tampered, DT007 reqeusts typosquat + install script, react major jump
```

MIT © Manas Jena. Built because reviewing lockfile diffs by eye does not scale, and supply-chain attacks live exactly where nobody looks.

## Contributing

Issues and pull requests are welcome. Please include a minimal reproduction
(input file or scenario) for bugs, and a failing test for behaviour changes.

```bash
pip install -e . pytest
python -m pytest -q
```

Keep changes small and deterministic: no network calls in tests, no new
runtime dependencies without discussion, and never print secret values in
reports or test output.
