# Photon Platform Agent Instructions

This file applies to `plugins/platforms/photon/**`.

## Work Scope

The work scope is the Photon CLI and Photon integration for Hermes Agent. Photon
is a bundled platform plugin, so implementation work belongs under this plugin,
not under model providers or unrelated Hermes core surfaces.

Allowed implementation paths:

- `plugins/platforms/photon/**`
- `tests/plugins/platforms/photon/**`
- `website/docs/user-guide/messaging/photon.md`, only when user-facing Photon
  behavior or commands change

Do not change code outside this scope for the Photon refactor. In particular, do
not edit `run_agent.py`, `cli.py`, `gateway/run.py`, `gateway/config.py`,
`hermes_cli/**`, `providers/**`, `plugins/model-providers/**`, `toolsets.py`, or
other platform plugins as part of this work. If a required behavior appears to
need a core Hermes change, stop and report that blocker instead of widening the
patch.

## Refactor Source

Before implementing Photon setup/runtime changes, read:

`/Users/raysmacbookair/Desktop/REFACTOR_IMPLEMENTATION_PLAN.md`

Treat the top section, `Update: Fixed hermes-agent Project Design`, and the
`Fixed-Project Implementation Plan` as the current contract. Those sections
supersede later references in the same document to user-selected project names
or `hermes photon setup [project_name] <phone>`.

Use the later sections and implementation log as target behavior and migration
context, not as permission to edit outside the Photon plugin scope.

## Current Target Contract

- Primary setup command: `hermes photon setup <+area-code-number>`.
- The dashboard project name is always exactly `hermes-agent`.
- Users do not choose a project during setup. Do not expose `--project-name` on
  the primary setup path, and reject extra project-name positionals.
- Keep `quick-setup` only as a compatibility wrapper that forwards to the same
  fixed-project setup flow.
- Add a single Photon CLI constant for the fixed project name and use it for
  project lookup, project creation, persistence, logs, status, and success
  output.

Project resolution must:

- authenticate to the Photon dashboard
- list visible dashboard projects
- find exact name matches for `hermes-agent`
- use the existing project when exactly one match exists
- create `hermes-agent` when no match exists
- fail clearly when duplicate exact matches exist
- persist `PHOTON_PROJECT_ID`, `PHOTON_PROJECT_SECRET`, and
  `PHOTON_PROJECT_NAME`
- treat a local `PHOTON_PROJECT_ID` mismatch as stale local state and require an
  explicit repair/reset before overwriting it

Phone reconciliation must:

- list project users before creating a new user
- match the provided E.164 operator phone across all Photon-exposed phone fields
- reuse an existing user without calling create-user when the phone already
  exists
- create a project user when the phone is missing
- persist `PHOTON_OPERATOR_PHONE`
- keep `PHOTON_ALLOWED_USERS` in sync unless access is intentionally open
- surface and persist/report the assigned Photon or iMessage number when Photon
  returns one

Primary runtime uses the Spectrum adapter module path described in the refactor
plan. New setup should stay on the local adapter path and must not reintroduce
Hermes-managed public callback or public exposure machinery.

Setup/status output should show the fixed project name, resolved project ID,
operator phone, assigned Photon/iMessage number when known, adapter state, and
gateway Photon state.

## Verification

For Photon refactor work, add or update focused tests in
`tests/plugins/platforms/photon/**`. Cover at least the CLI contract, fixed
project resolution, duplicate project failure, stale local project handling,
phone reuse/create behavior, assigned-number reporting, and the absence of
legacy public-callback calls in the new setup path.

Preferred local checks:

```bash
scripts/run_tests.sh tests/plugins/platforms/photon
python -m py_compile plugins/platforms/photon/*.py
node --check plugins/platforms/photon/sidecar/index.mjs
git diff --check
```
