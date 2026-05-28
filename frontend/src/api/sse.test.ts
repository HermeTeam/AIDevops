import { describe, expect, it, vi } from "vitest";

import { parseSseStream } from "./sse";

describe("parseSseStream", () => {
  it("parses text and done events", async () => {
    const chunks = [
      'data: {"type":"text_delta","data":"hello"}\n\n',
      'data: {"type":"done","thread_id":"thread-1"}\n\n',
    ];

    const stream = new ReadableStream<Uint8Array>({
      start(controller) {
        chunks.forEach((chunk) => controller.enqueue(new TextEncoder().encode(chunk)));
        controller.close();
      },
    });

    const response = new Response(stream);
    const onEvent = vi.fn();
    const onError = vi.fn();
    const onComplete = vi.fn();

    parseSseStream(response, onEvent, onError, onComplete);
    await new Promise((resolve) => setTimeout(resolve, 20));

    expect(onEvent).toHaveBeenCalledWith(expect.objectContaining({ type: "text_delta", data: "hello" }));
    expect(onComplete).toHaveBeenCalled();
    expect(onError).not.toHaveBeenCalled();
  });
});
