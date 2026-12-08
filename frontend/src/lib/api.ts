export type Conversation = {
  id: string;
  title: string | null;
  created_at: string;
  updated_at: string;
};

export type ChatMessage = {
  id: string;
  conversation_id: string;
  sequence: number;
  role: "system" | "user" | "assistant" | "tool";
  content: string;
  created_at: string;
  updated_at: string;
  sources: MessageSource[];
};

export type MessageSource = {
  chunk_id: string;
  filename: string;
  page_number: number | null;
  retrieval_rank: number;
  retrieval_score: number | null;
};

export type ConversationDetail = Conversation & {
  messages: ChatMessage[];
};

export type ConversationMessagePair = {
  user_message: ChatMessage;
  assistant_message: ChatMessage;
};

type MessageStreamEvent =
  | { type: "token"; content: string }
  | { type: "done"; data: ConversationMessagePair }
  | { type: "error"; detail: string };

export type DocumentRecord = {
  id: string;
  filename: string;
  content_type: string;
  file_size_bytes: number;
  checksum_sha256: string | null;
  processing_status: "uploaded" | "queued" | "processing" | "processed" | "failed";
  metadata: Record<string, unknown>;
  created_at: string;
  updated_at: string;
};

export type DocumentDetail = DocumentRecord & {
  chunk_count: number;
};

const configuredApiBaseUrl =
  process.env.NEXT_PUBLIC_API_BASE_URL ??
  process.env.NEXT_PUBLIC_API_URL ??
  "http://127.0.0.1:8000/api/v1";
const normalizedApiBaseUrl = configuredApiBaseUrl.replace(/\/+$/, "");
const apiBaseUrl = normalizedApiBaseUrl.endsWith("/api/v1")
  ? normalizedApiBaseUrl
  : `${normalizedApiBaseUrl}/api/v1`;

function getErrorMessage(payload: unknown, fallback: string): string {
  if (typeof payload !== "object" || payload === null || !("detail" in payload)) {
    return fallback;
  }

  const detail = payload.detail;
  if (typeof detail === "string") return detail;

  if (Array.isArray(detail)) {
    const messages = detail.flatMap((item: unknown) => {
      if (
        typeof item === "object" &&
        item !== null &&
        "msg" in item &&
        typeof item.msg === "string"
      ) {
        return [item.msg];
      }

      return [];
    });

    if (messages.length > 0) return messages.join(" ");
  }

  return fallback;
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null;
}

function isMessageSource(value: unknown): value is MessageSource {
  return (
    isRecord(value) &&
    typeof value.chunk_id === "string" &&
    typeof value.filename === "string" &&
    (typeof value.page_number === "number" || value.page_number === null) &&
    typeof value.retrieval_rank === "number" &&
    (typeof value.retrieval_score === "number" ||
      value.retrieval_score === null)
  );
}

function isChatMessage(value: unknown): value is ChatMessage {
  return (
    isRecord(value) &&
    typeof value.id === "string" &&
    typeof value.conversation_id === "string" &&
    typeof value.sequence === "number" &&
    (value.role === "system" ||
      value.role === "user" ||
      value.role === "assistant" ||
      value.role === "tool") &&
    typeof value.content === "string" &&
    typeof value.created_at === "string" &&
    typeof value.updated_at === "string" &&
    Array.isArray(value.sources) &&
    value.sources.every(isMessageSource)
  );
}

function isConversationMessagePair(
  value: unknown,
): value is ConversationMessagePair {
  return (
    isRecord(value) &&
    isChatMessage(value.user_message) &&
    isChatMessage(value.assistant_message)
  );
}

function parseMessageStreamEvent(line: string): MessageStreamEvent {
  let value: unknown;
  try {
    value = JSON.parse(line) as unknown;
  } catch (error) {
    if (!(error instanceof SyntaxError)) throw error;
    throw new Error("The server returned an invalid message stream.");
  }

  if (!isRecord(value)) {
    throw new Error("The server returned an invalid message stream.");
  }
  if (value.type === "token" && typeof value.content === "string") {
    return { type: "token", content: value.content };
  }
  if (value.type === "done" && isConversationMessagePair(value.data)) {
    return { type: "done", data: value.data };
  }
  if (value.type === "error" && typeof value.detail === "string") {
    return { type: "error", detail: value.detail };
  }
  throw new Error("The server returned an invalid message stream.");
}

async function request(
  path: string,
  init: RequestInit = {},
): Promise<Response> {
  const response = await fetch(`${apiBaseUrl}${path}`, {
    ...init,
    headers: {
      ...(init.body ? { "Content-Type": "application/json" } : {}),
      ...init.headers,
    },
  });

  if (!response.ok) {
    let message = `Request failed with status ${response.status}.`;
    const body = await response.text();

    if (body) {
      try {
        message = getErrorMessage(JSON.parse(body) as unknown, message);
      } catch (error) {
        if (!(error instanceof SyntaxError)) throw error;
        message = body;
      }
    }

    throw new Error(message);
  }

  return response;
}

export async function checkBackendHealth(
  signal?: AbortSignal,
): Promise<boolean> {
  const response = await request("/health", { signal });
  const health = (await response.json()) as { status?: string };
  return health.status === "healthy";
}

export async function listConversations(
  signal?: AbortSignal,
): Promise<Conversation[]> {
  const response = await request("/conversations", { signal });
  return (await response.json()) as Conversation[];
}

export async function createConversation(
  title?: string,
): Promise<Conversation> {
  const response = await request("/conversations", {
    method: "POST",
    body: JSON.stringify(title ? { title } : {}),
  });
  return (await response.json()) as Conversation;
}

export async function getConversation(
  id: string,
  signal?: AbortSignal,
): Promise<ConversationDetail> {
  const response = await request(`/conversations/${encodeURIComponent(id)}`, {
    signal,
  });
  return (await response.json()) as ConversationDetail;
}

export async function sendConversationMessage(
  id: string,
  content: string,
  onToken: (token: string) => void,
): Promise<ConversationMessagePair> {
  const response = await request(
    `/conversations/${encodeURIComponent(id)}/messages`,
    {
    method: "POST",
    body: JSON.stringify({ content }),
    },
  );
  if (!response.body) {
    throw new Error("The server did not return a message stream.");
  }

  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  let result: ConversationMessagePair | null = null;

  function consumeLine(line: string) {
    if (!line.trim()) return;

    const event = parseMessageStreamEvent(line);
    if (event.type === "token") {
    onToken(event.content);
    } else if (event.type === "done") {
    result = event.data;
    } else {
    throw new Error(event.detail);
    }
  }

  try {
    while (true) {
    const { done, value } = await reader.read();
    if (value) {
      buffer += decoder.decode(value, { stream: !done });
    } else if (done) {
      buffer += decoder.decode();
    }

    let newlineIndex = buffer.indexOf("\n");
    while (newlineIndex !== -1) {
      consumeLine(buffer.slice(0, newlineIndex));
      buffer = buffer.slice(newlineIndex + 1);
      newlineIndex = buffer.indexOf("\n");
    }

    if (done) break;
    }

    if (buffer.trim()) consumeLine(buffer);
  } finally {
    reader.releaseLock();
  }

  if (!result) {
    throw new Error("The server ended the message stream without a result.");
  }

  return result;
}

export async function deleteConversation(id: string): Promise<void> {
  await request(`/conversations/${encodeURIComponent(id)}`, {
    method: "DELETE",
  });
}

export async function listDocuments(
  signal?: AbortSignal,
): Promise<DocumentRecord[]> {
  const response = await request("/documents", { signal });
  return (await response.json()) as DocumentRecord[];
}

export async function getDocument(
  id: string,
  signal?: AbortSignal,
): Promise<DocumentDetail> {
  const response = await request(`/documents/${encodeURIComponent(id)}`, {
    signal,
  });
  return (await response.json()) as DocumentDetail;
}

export async function uploadDocument(
  file: File,
  onProgress: (percentage: number) => void,
): Promise<DocumentRecord> {
  return new Promise((resolve, reject) => {
    const xhr = new XMLHttpRequest();
    const formData = new FormData();
    formData.append("file", file);

    xhr.open("POST", `${apiBaseUrl}/documents`);
    xhr.upload.addEventListener("progress", (event) => {
      if (event.lengthComputable) {
        onProgress(Math.round((event.loaded / event.total) * 100));
      }
    });
    xhr.addEventListener("load", () => {
      if (xhr.status < 200 || xhr.status >= 300) {
        let payload: unknown;
        try {
          payload = JSON.parse(xhr.responseText) as unknown;
        } catch (error) {
          if (!(error instanceof SyntaxError)) {
            reject(error);
            return;
          }
          reject(
            new Error(
              xhr.responseText || `Upload failed with status ${xhr.status}.`,
            ),
          );
          return;
        }
        reject(
          new Error(
            getErrorMessage(payload, `Upload failed with status ${xhr.status}.`),
          ),
        );
        return;
      }

      try {
        resolve(JSON.parse(xhr.responseText) as DocumentRecord);
      } catch (error) {
        if (!(error instanceof SyntaxError)) {
          reject(error);
          return;
        }
        reject(new Error("The server returned an invalid upload response."));
      }
    });
    xhr.addEventListener("error", () => {
      reject(
        new Error(
          "Could not reach the backend. Check that the API is running.",
        ),
      );
    });
    xhr.addEventListener("abort", () => {
      reject(new Error("The document upload was cancelled."));
    });
    xhr.send(formData);
  });
}

export async function deleteDocument(id: string): Promise<void> {
  await request(`/documents/${encodeURIComponent(id)}`, {
    method: "DELETE",
  });
}
