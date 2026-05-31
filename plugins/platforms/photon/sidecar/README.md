# Photon adapter module

Private Node worker used by `plugins/platforms/photon/adapter.py` to call the
Photon Spectrum TypeScript SDK (`spectrum-ts`).

The Python adapter is the Hermes boundary. This module only handles SDK calls
over stdin/stdout JSON lines:

- subscribes to `app.messages`
- emits normalized inbound Spectrum events to `adapter.py`
- accepts send, typing, status, and shutdown commands from `adapter.py`
- calls `space.send(...)` for outbound messages

It does not expose HTTP endpoints, register webhooks, or manage tunnels.

## Install

```bash
cd plugins/platforms/photon/sidecar
npm install
```

The `hermes photon setup <phone>` command runs `npm install` here when adapter
module dependencies are missing.

## Runtime

In normal use, do not run this process directly. The Hermes gateway loads the
Photon Python adapter, and the adapter supervises this worker as a private child
process.
