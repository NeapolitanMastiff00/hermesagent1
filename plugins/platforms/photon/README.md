# Photon Platform Plugin

Photon connects Hermes to iMessage through the Photon Spectrum SDK.

The runtime boundary is `plugins/platforms/photon/adapter.py`. The Python
adapter owns Hermes-specific behavior:

- Spectrum SDK event normalization
- `MessageEvent` creation
- outbound payload construction
- `SendResult` mapping
- adapter health/status and current-home runtime state

The Spectrum SDK currently runs in Node, so `adapter.py` starts a private
adapter module process over stdio. That process is an implementation detail and
does not expose HTTP endpoints.

## Setup Contract

Primary setup command:

```bash
hermes photon setup +15105550123
```

Setup always uses the fixed Photon dashboard project name `hermes-agent`.
Users do not choose a project name on the primary setup path.

Setup reconciles:

1. Photon dashboard login.
2. Exact `hermes-agent` project lookup or creation.
3. Spectrum project credentials for the current Hermes home.
4. Operator phone user lookup or creation.
5. `PHOTON_ALLOWED_USERS` for the operator phone unless access is open.
6. Adapter module dependencies in `plugins/platforms/photon/sidecar`.
7. `platforms.photon.enabled=true` in `config.yaml`.

Setup does not start a gateway. Start or restart the Hermes gateway after setup
so the gateway can load `adapter.py`, start the SDK worker, and subscribe to the
Spectrum stream.

`quick-setup` remains only as an alias for the same fixed-project setup flow.

## Runtime Flow

Inbound:

```text
Photon Spectrum SDK
  -> private adapter module process
  -> plugins/platforms/photon/adapter.py
  -> Hermes gateway MessageEvent
```

Outbound:

```text
Hermes gateway SendResult request
  -> plugins/platforms/photon/adapter.py
  -> private adapter module process
  -> Photon Spectrum SDK
```

The adapter writes current-home runtime state to:

```text
<HERMES_HOME>/photon/adapter-runtime.json
```

That state records the worker PID, project ID, operator phone, start time,
adapter health, SDK connection state, last event/send time, and last error.

## Commands

```bash
hermes photon login
hermes photon setup +15105550123
hermes photon quick-setup --phone +15105550123
hermes photon allow-phone +15105550123
hermes photon status
hermes photon reset
hermes photon reset --all
hermes photon projects list
hermes photon projects select <project-id>
```

`projects select` is a diagnostic/manual binding command. The primary setup
path still resolves only the fixed `hermes-agent` project.

## Important Environment

Setup writes these values to the current Hermes home:

```text
PHOTON_PROJECT_ID
PHOTON_PROJECT_SECRET
PHOTON_PROJECT_NAME=hermes-agent
PHOTON_OPERATOR_PHONE
PHOTON_ASSIGNED_PHONE_NUMBER
PHOTON_ALLOWED_USERS
```

Optional runtime settings:

```text
PHOTON_NODE_BIN
PHOTON_API_HOST
PHOTON_DASHBOARD_HOST
PHOTON_ALLOW_ALL_USERS
PHOTON_HOME_CHANNEL
PHOTON_HOME_CHANNEL_NAME
```

## Status Output

`hermes photon status` reports the fixed project, Spectrum credential validity,
operator phone, assigned number when known, adapter module dependency state,
adapter runtime state, sender authorization, and the next action.

If adapter runtime is not healthy after setup, start or restart the gateway. The
gateway is responsible for constructing the Photon platform adapter.

## Reset

`hermes photon reset` clears local Photon project/runtime identity for the
current Hermes home and keeps the dashboard login token.

`hermes photon reset --all` also clears the dashboard login token after
confirmation.

Neither reset command deletes Photon dashboard projects or users.

## Local Development Checks

```bash
scripts/run_tests.sh tests/plugins/platforms/photon
python -m py_compile plugins/platforms/photon/*.py
node --check plugins/platforms/photon/sidecar/index.mjs
git diff --check
```
