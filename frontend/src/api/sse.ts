type StreamEventHandler = (event: StreamEventPayload) => void;
type StreamCompleteHandler = (event: StreamEventPayload) => void;

export interface StreamEventPayload {
  type: string;
  data?: string | null;
  tool_name?: string | null;
  capsule_id?: string | null;
  artifact_id?: string | null;
  message_id?: string | null;
  tool_output?: Record<string, unknown> | null;
  error_reason?: string | null;
  error_message?: string | null;
  thread_id?: string | null;
}

export function parseSseStream(
  response: Response,
  onEvent: StreamEventHandler,
  onError: (error: Error) => void,
  onComplete: StreamCompleteHandler,
): AbortController {
  const controller = new AbortController();

  async function readStream() {
    if (!response.body) {
      onError(new Error("Response has no body"));
      return;
    }

    const reader = response.body.getReader();
    const decoder = new TextDecoder();
    let buffer = "";

    try {
      let done = false;
      while (!done) {
        const result = await reader.read();
        done = result.done;
        buffer += decoder.decode(result.value, { stream: !done });

        const lines = buffer.split("\n");
        buffer = lines.pop() ?? "";

        for (const line of lines) {
          const trimmed = line.trim();
          if (!trimmed || !trimmed.startsWith("data: ")) continue;

          try {
            const payload: StreamEventPayload = JSON.parse(trimmed.slice(6));
            if (payload.type === "error") {
              onError(new Error(payload.error_message ?? "Stream error"));
              controller.abort();
              return;
            }
            if (payload.type === "done") {
              onComplete(payload);
              return;
            }
            onEvent(payload);
          } catch {
            // skip unparseable lines
          }
        }
      }

      // process remaining buffer
      if (buffer.trim().startsWith("data: ")) {
        try {
          const payload: StreamEventPayload = JSON.parse(buffer.trim().slice(6));
          if (payload.type === "done") onComplete(payload);
          else onEvent(payload);
        } catch {
          // skip
        }
      }
    } catch (err) {
      if (!controller.signal.aborted) {
        onError(err instanceof Error ? err : new Error("Stream read failed"));
      }
    }
  }

  void readStream();
  return controller;
}
