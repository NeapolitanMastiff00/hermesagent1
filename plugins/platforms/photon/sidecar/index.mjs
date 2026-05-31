// Hermes Agent — Photon Spectrum private worker
//
// This process is launched by plugins/platforms/photon/adapter.py. It is a
// private stdio bridge to the TypeScript-only Spectrum SDK; it does not listen
// on HTTP ports and it does not expose a user-facing service.
//
// Protocol:
//   stdout JSON lines:
//     {type:"ready", pid, startedAt, protocolVersion}
//     {type:"event", event:{...normalized Spectrum event...}}
//     {type:"response", requestId, ok, data}
//     {type:"response", requestId, ok:false, error:{code,message,retryable}}
//     {type:"fatal"|"stream_error", error:{code,message,retryable}}
//   stdin JSON lines:
//     {requestId, type:"send", spaceId, text, replyTo?}
//     {requestId, type:"typing", spaceId}
//     {requestId, type:"status"}
//     {requestId, type:"shutdown"}

import readline from "node:readline";

const projectId = process.env.PHOTON_PROJECT_ID;
const projectSecret = process.env.PHOTON_PROJECT_SECRET;

function emit(payload) {
  process.stdout.write(JSON.stringify(payload) + "\n");
}

function errorPayload(error) {
  const message =
    error && error.stack
      ? String(error.stack)
      : String(error && error.message ? error.message : error);
  const code = String(
    (error && (error.code || error.name || error.status || error.statusCode)) ||
      "SDK_ERROR",
  );
  return {
    code,
    message,
    retryable: isRetryableError(error, message, code),
  };
}

function isRetryableError(error, message, code) {
  const text = `${code} ${message || ""}`.toLowerCase();
  if (
    text.includes("unavailable") ||
    text.includes("deadline") ||
    text.includes("timeout") ||
    text.includes("temporar") ||
    text.includes("connection") ||
    text.includes("network") ||
    text.includes("econnreset") ||
    text.includes("econnrefused") ||
    text.includes("session")
  ) {
    return true;
  }
  const status = error && (error.status || error.statusCode || error.code);
  return (
    status === 408 ||
    status === 409 ||
    status === 429 ||
    (typeof status === "number" && status >= 500)
  );
}

function plain(value, depth = 0, seen = new Set()) {
  if (
    value == null ||
    typeof value === "string" ||
    typeof value === "number" ||
    typeof value === "boolean"
  ) {
    return value;
  }
  if (typeof value === "bigint") {
    return value.toString();
  }
  if (typeof value === "function" || typeof value === "symbol") {
    return undefined;
  }
  if (seen.has(value)) {
    return undefined;
  }
  if (depth >= 4) {
    return String(value);
  }
  seen.add(value);
  if (Array.isArray(value)) {
    return value
      .map((item) => plain(item, depth + 1, seen))
      .filter((item) => item !== undefined);
  }
  const out = {};
  for (const [key, item] of Object.entries(value)) {
    const normalized = plain(item, depth + 1, seen);
    if (normalized !== undefined) {
      out[key] = normalized;
    }
  }
  seen.delete(value);
  return out;
}

function firstString(...values) {
  for (const value of values) {
    if (typeof value === "string" && value.trim()) {
      return value;
    }
  }
  return "";
}

function normalizeContent(message) {
  const directText = firstString(message?.text, message?.body, message?.message);
  const content = message?.content;
  if (directText) {
    return { type: "text", text: directText };
  }
  if (typeof content === "string") {
    return { type: "text", text: content };
  }
  if (content && typeof content === "object") {
    const type = firstString(content.type, content.kind) || "unknown";
    if (type === "text") {
      return {
        type: "text",
        text: firstString(content.text, content.body, content.value),
      };
    }
    return {
      type,
      text: firstString(
        content.text,
        content.body,
        content.name,
        content.filename,
      ),
      name: firstString(content.name, content.filename),
      mimeType: firstString(content.mimeType, content.mime, content.contentType),
      raw: plain(content),
    };
  }
  const attachments = message?.attachments;
  if (Array.isArray(attachments) && attachments.length > 0) {
    const first = attachments[0] || {};
    return {
      type: "attachment",
      name: firstString(first.name, first.filename),
      mimeType: firstString(first.mimeType, first.mime, first.contentType),
      raw: plain(first),
    };
  }
  return { type: "unknown" };
}

function normalizeSpace(space, message) {
  const rawSpace = message?.space || {};
  const id = firstString(
    space?.id,
    rawSpace.id,
    message?.spaceId,
    message?.chatId,
    message?.conversationId,
  );
  return {
    id,
    name: firstString(space?.name, rawSpace.name, rawSpace.displayName, id),
    type: firstString(space?.type, rawSpace.type),
    raw: plain(rawSpace),
  };
}

function normalizeSender(message) {
  const sender = message?.sender || message?.from || message?.author || {};
  const id = firstString(
    sender.id,
    sender.userId,
    sender.phone,
    sender.address,
    message?.senderId,
    message?.fromId,
    message?.from,
  );
  return {
    id,
    name: firstString(sender.name, sender.displayName, sender.handle, id),
    raw: plain(sender),
  };
}

function normalizeEvent(space, message) {
  return {
    id: firstString(message?.id, message?.messageId, message?.uuid),
    platform: firstString(message?.platform, "imessage"),
    timestamp: firstString(
      message?.timestamp,
      message?.createdAt,
      message?.created_at,
    ),
    space: normalizeSpace(space, message),
    sender: normalizeSender(message),
    content: normalizeContent(message),
    raw: plain(message),
  };
}

function dmAddressFromSpaceId(spaceId) {
  if (typeof spaceId !== "string") {
    return "";
  }
  if (spaceId.startsWith("any;-;")) {
    return spaceId.slice("any;-;".length);
  }
  if (spaceId.startsWith("+")) {
    return spaceId;
  }
  return "";
}

if (!projectId || !projectSecret) {
  emit({
    type: "fatal",
    error: {
      code: "MISSING_CREDENTIALS",
      message: "PHOTON_PROJECT_ID and PHOTON_PROJECT_SECRET are required",
      retryable: false,
    },
  });
  process.exit(2);
}

let Spectrum;
let imessage;
let spectrumText;
try {
  ({ Spectrum, text: spectrumText } = await import("spectrum-ts"));
  ({ imessage } = await import("spectrum-ts/providers/imessage"));
} catch (error) {
  emit({
    type: "fatal",
    error: {
      code: "MISSING_SPECTRUM_SDK",
      message:
        "spectrum-ts is not installed. Run npm install inside plugins/platforms/photon/sidecar. " +
        (error && error.message ? error.message : String(error)),
      retryable: false,
    },
  });
  process.exit(3);
}

let app;
try {
  app = await Spectrum({
    projectId,
    projectSecret,
    providers: [imessage.config()],
  });
} catch (error) {
  emit({ type: "fatal", error: errorPayload(error) });
  process.exit(4);
}

const cachedSpaces = new Map();

function cacheSpace(space) {
  if (
    space &&
    typeof space.id === "string" &&
    typeof space.send === "function"
  ) {
    cachedSpaces.set(space.id, space);
  }
}

async function resolveSpace(spaceId) {
  const cached = cachedSpaces.get(spaceId);
  if (cached) {
    return cached;
  }
  const provider = imessage(app);
  const address = dmAddressFromSpaceId(spaceId);
  if (address && typeof provider.space === "function") {
    const space = await provider.space(address);
    cacheSpace(space);
    return space;
  }
  throw Object.assign(new Error(`unable to resolve Spectrum space ${spaceId}`), {
    code: "SPACE_NOT_FOUND",
  });
}

async function handleCommand(command) {
  const requestId = command.requestId;
  const type = command.type;
  try {
    if (type === "status") {
      emit({
        type: "response",
        requestId,
        ok: true,
        data: {
          connected: true,
          pid: process.pid,
          cachedSpaces: cachedSpaces.size,
        },
      });
      return;
    }

    if (type === "shutdown") {
      emit({ type: "response", requestId, ok: true, data: { stopping: true } });
      await shutdown("command");
      return;
    }

    if (type === "send") {
      const spaceId = command.spaceId;
      const messageText = command.text;
      if (!spaceId || typeof messageText !== "string") {
        throw Object.assign(new Error("spaceId and text are required"), {
          code: "BAD_PAYLOAD",
          retryable: false,
        });
      }
      const space = await resolveSpace(spaceId);
      if (command.replyTo) {
        emit({
          type: "log",
          level: "debug",
          message:
            "replyTo is not supported by spectrum-ts send yet; sending a plain message",
        });
      }
      const result = await space.send(spectrumText(messageText));
      emit({
        type: "response",
        requestId,
        ok: true,
        data: {
          messageId: result?.id || result?.messageId || null,
          raw: plain(result),
        },
      });
      return;
    }

    if (type === "typing") {
      if (!command.spaceId) {
        throw Object.assign(new Error("spaceId is required"), {
          code: "BAD_PAYLOAD",
          retryable: false,
        });
      }
      const space = await resolveSpace(command.spaceId);
      if (typeof space.typing === "function") {
        await space.typing();
      } else if (typeof space.setTyping === "function") {
        await space.setTyping(true);
      }
      emit({ type: "response", requestId, ok: true, data: {} });
      return;
    }

    throw Object.assign(new Error(`unknown command ${type}`), {
      code: "BAD_PAYLOAD",
      retryable: false,
    });
  } catch (error) {
    const payload = errorPayload(error);
    if (error && Object.prototype.hasOwnProperty.call(error, "retryable")) {
      payload.retryable = Boolean(error.retryable);
    }
    emit({ type: "response", requestId, ok: false, error: payload });
  }
}

(async () => {
  try {
    for await (const [space, message] of app.messages) {
      cacheSpace(space);
      emit({ type: "event", event: normalizeEvent(space, message) });
    }
    emit({
      type: "stream_error",
      error: {
        code: "STREAM_ENDED",
        message: "Spectrum inbound stream ended",
        retryable: true,
      },
    });
    process.exit(12);
  } catch (error) {
    emit({ type: "stream_error", error: errorPayload(error) });
    process.exit(12);
  }
})();

const rl = readline.createInterface({ input: process.stdin });
rl.on("line", (line) => {
  let command;
  try {
    command = JSON.parse(line);
  } catch {
    emit({
      type: "error",
      error: {
        code: "BAD_JSON",
        message: "invalid worker command JSON",
        retryable: false,
      },
    });
    return;
  }
  void handleCommand(command);
});

emit({
  type: "ready",
  pid: process.pid,
  startedAt: new Date().toISOString(),
  protocolVersion: 1,
});

let shuttingDown = false;
async function shutdown(reason) {
  if (shuttingDown) {
    return;
  }
  shuttingDown = true;
  try {
    await Promise.race([
      app.stop(),
      new Promise((resolve) => setTimeout(resolve, 3000)),
    ]);
  } catch (error) {
    emit({
      type: "log",
      level: "debug",
      message: `app.stop failed during ${reason}: ${String(error)}`,
    });
  }
  process.exit(0);
}

process.on("SIGINT", () => void shutdown("SIGINT"));
process.on("SIGTERM", () => void shutdown("SIGTERM"));
