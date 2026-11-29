export type StreamEvent = { type: string; [key: string]: unknown };

export class SSEDecoder {
  private buffer = "";

  push(chunk: string): StreamEvent[] {
    this.buffer += chunk;
    const events: StreamEvent[] = [];
    let boundary: number;
    while ((boundary = this.buffer.indexOf("\n\n")) >= 0) {
      const block = this.buffer.slice(0, boundary);
      this.buffer = this.buffer.slice(boundary + 2);
      const event = decodeBlock(block);
      if (event) events.push(event);
    }
    return events;
  }

  finish(): StreamEvent[] {
    const event = decodeBlock(this.buffer);
    this.buffer = "";
    return event ? [event] : [];
  }
}

function decodeBlock(block: string): StreamEvent | null {
  const data = block.split(/\r?\n/).find((line) => line.startsWith("data: "));
  if (!data) return null;
  try {
    const event: unknown = JSON.parse(data.slice(6));
    return event && typeof event === "object" && "type" in event ? event as StreamEvent : null;
  } catch {
    return null;
  }
}

export function parseSSEEvents(chunks: string[]): StreamEvent[] {
  const decoder = new SSEDecoder();
  return [...chunks.flatMap((chunk) => decoder.push(chunk)), ...decoder.finish()];
}
