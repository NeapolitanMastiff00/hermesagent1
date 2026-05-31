---
sidebar_position: 18
---

# Photon iMessage

Connect Hermes to iMessage through [Photon][photon] and the Photon Spectrum SDK.

## Architecture

Photon uses a single Hermes-owned adapter boundary:

```text
Photon Spectrum SDK
  -> plugins/platforms/photon/adapter.py
  -> Hermes gateway MessageEvent / SendResult
```

The Python adapter owns Hermes behavior: inbound event normalization, sender
authorization, `MessageEvent` creation, outbound payload construction,
`SendResult` mapping, health/status, and current-home runtime state.

The Spectrum SDK currently runs from a private Node adapter module because the
SDK is TypeScript-based. Hermes starts that module over stdio from
`adapter.py`; it is not a public server and does not expose local or public HTTP
endpoints.

## Prerequisites

- A Photon account at [app.photon.codes][app].
- Node.js 20.18.1 or newer on PATH, or `PHOTON_NODE_BIN` pointing at Node.
- A phone number in E.164 format, such as `+15105550123`.

## First-Time Setup

```bash
hermes photon setup +15105550123
```

Setup always uses the Photon dashboard project name `hermes-agent`. You do not
choose a project name.

Setup will:

- validate or run Photon dashboard login
- find or create the fixed `hermes-agent` project
- store Spectrum project credentials for the current Hermes home
- find or create the operator phone user
- authorize the operator phone for Hermes gateway access
- install adapter module dependencies when needed
- enable `platforms.photon.enabled=true`

After setup, start or restart the Hermes gateway. The gateway loads
`plugins/platforms/photon/adapter.py`, and the adapter starts the private SDK
worker and subscribes to inbound Spectrum events.

## Commands

```bash
hermes photon login
hermes photon setup +15105550123
hermes photon quick-setup --phone +15105550123
hermes photon allow-phone +15105550123
hermes photon status
hermes photon reset
hermes photon reset --all
```

`quick-setup` is a compatibility alias for `setup`.

## Status

```bash
hermes photon status
```

Status shows:

- current Hermes home and env path
- dashboard login state
- Spectrum credential validity
- fixed project name and project ID
- operator phone
- assigned Photon/iMessage number when Photon returns one
- adapter module dependency state
- adapter runtime health
- authorized sender state
- next step

The adapter runtime state is stored under the current Hermes home:

```text
<HERMES_HOME>/photon/adapter-runtime.json
```

If status says the adapter is not running after setup, start or restart the
gateway.

## Environment

Setup manages the primary values:

| Variable | Purpose |
| --- | --- |
| `PHOTON_PROJECT_ID` | Spectrum project ID. |
| `PHOTON_PROJECT_SECRET` | Spectrum project secret. |
| `PHOTON_PROJECT_NAME` | Always `hermes-agent` for setup. |
| `PHOTON_OPERATOR_PHONE` | Operator phone passed to setup. |
| `PHOTON_ASSIGNED_PHONE_NUMBER` | Assigned Photon/iMessage number, when known. |
| `PHOTON_ALLOWED_USERS` | Authorized senders. |

Optional values:

| Variable | Purpose |
| --- | --- |
| `PHOTON_NODE_BIN` | Node binary override. |
| `PHOTON_API_HOST` | Spectrum API host override. |
| `PHOTON_DASHBOARD_HOST` | Dashboard API host override. |
| `PHOTON_ALLOW_ALL_USERS` | Development-only sender allowlist bypass. |
| `PHOTON_HOME_CHANNEL` | Default Spectrum space for notifications. |
| `PHOTON_HOME_CHANNEL_NAME` | Human label for the home channel. |

## Reset

```bash
hermes photon reset
hermes photon reset --all
```

`reset` clears local Photon project/runtime identity for the current Hermes
home. `reset --all` also clears the Photon dashboard login token after
confirmation.

Neither command deletes Photon dashboard projects or users.

[photon]: https://photon.codes/
[app]: https://app.photon.codes/
