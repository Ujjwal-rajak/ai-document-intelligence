"use client";

import {
  ArrowUp,
  Bot,
  Check,
  ChevronDown,
  FileText,
  Menu,
  MoreHorizontal,
  Pencil,
  Plus,
  Search,
  Trash2,
  Upload,
  X,
} from "lucide-react";
import { ChangeEvent, FormEvent, useEffect, useRef, useState } from "react";

type Message = {
  id: number;
  role: "user" | "assistant";
  content: string;
};

type Conversation = {
  id: number;
  title: string;
};

const starterConversations: Conversation[] = [
  { id: 1, title: "Quarterly report summary" },
  { id: 2, title: "Contract comparison" },
  { id: 3, title: "Research paper notes" },
];

const starterMessages: Message[] = [
  {
    id: 1,
    role: "assistant",
    content:
      "Welcome back. Upload a document or ask a question to start exploring.",
  },
];

export default function ChatWorkspace() {
  const [backendStatus, setBackendStatus] = useState<
    "checking" | "healthy" | "unavailable"
  >("checking");
  const [sidebarOpen, setSidebarOpen] = useState(false);
  const [conversations, setConversations] = useState(starterConversations);
  const [activeConversation, setActiveConversation] = useState(1);
  const [messages, setMessages] = useState(starterMessages);
  const [draft, setDraft] = useState("");
  const [attachments, setAttachments] = useState<string[]>([]);
  const [menuConversation, setMenuConversation] = useState<number | null>(null);
  const [renamingConversation, setRenamingConversation] = useState<number | null>(
    null,
  );
  const [renameValue, setRenameValue] = useState("");
  const [isGenerating, setIsGenerating] = useState(false);
  const fileInputRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    const apiUrl =
      process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";
    const controller = new AbortController();

    async function checkBackendHealth() {
      try {
        const response = await fetch(`${apiUrl}/api/v1/health`, {
          signal: controller.signal,
        });

        if (!response.ok) throw new Error("Backend health check failed");

        const health = (await response.json()) as { status?: string };
        setBackendStatus(health.status === "healthy" ? "healthy" : "unavailable");
      } catch (error) {
        if (!(error instanceof DOMException && error.name === "AbortError")) {
          setBackendStatus("unavailable");
        }
      }
    }

    void checkBackendHealth();

    return () => controller.abort();
  }, []);

  function startNewChat() {
    const nextId = Math.max(0, ...conversations.map((chat) => chat.id)) + 1;
    setConversations([{ id: nextId, title: "Untitled chat" }, ...conversations]);
    setActiveConversation(nextId);
    setMessages([]);
    setDraft("");
    setAttachments([]);
    setSidebarOpen(false);
  }

  function selectConversation(conversation: Conversation) {
    setActiveConversation(conversation.id);
    setMessages([]);
    setSidebarOpen(false);
  }

  function deleteConversation(id: number) {
    const remaining = conversations.filter((conversation) => conversation.id !== id);
    setConversations(remaining);
    setMenuConversation(null);

    if (activeConversation === id) {
      setActiveConversation(remaining[0]?.id ?? 0);
      setMessages([]);
    }
  }

  function beginRename(conversation: Conversation) {
    setRenamingConversation(conversation.id);
    setRenameValue(conversation.title);
    setMenuConversation(null);
  }

  function saveRename(id: number) {
    const title = renameValue.trim();
    if (!title) {
      setRenamingConversation(null);
      return;
    }

    setConversations((current) =>
      current.map((conversation) =>
        conversation.id === id ? { ...conversation, title } : conversation,
      ),
    );
    setRenamingConversation(null);
  }

  function handleFiles(event: ChangeEvent<HTMLInputElement>) {
    const names = Array.from(event.target.files ?? []).map((file) => file.name);
    setAttachments((current) => [...new Set([...current, ...names])]);
    event.target.value = "";
  }

  function submitMessage(event: FormEvent) {
    event.preventDefault();
    const content = draft.trim();
    if (!content && attachments.length === 0) return;

    const messageContent =
      content ||
      `Analyze ${attachments.join(", ")}`;
    setMessages((current) => [
      ...current,
      { id: Date.now(), role: "user", content: messageContent },
    ]);
    setDraft("");
    setAttachments([]);
    setIsGenerating(true);

    window.setTimeout(() => {
      setMessages((current) => [
        ...current,
        {
          id: Date.now() + 1,
          role: "assistant",
          content:
            "Your request is ready for the document engine. Backend document processing will be connected in a later phase.",
        },
      ]);
      setIsGenerating(false);
    }, 700);
  }

  return (
    <main className="flex h-screen overflow-hidden bg-[#f7f8fa] text-slate-950">
      {sidebarOpen && (
        <button
          aria-label="Close sidebar"
          className="fixed inset-0 z-20 bg-slate-950/20 md:hidden"
          onClick={() => setSidebarOpen(false)}
        />
      )}

      <aside
        className={`fixed inset-y-0 left-0 z-30 flex w-[280px] flex-col border-r border-slate-200 bg-[#f1f3f5] p-3 transition-transform md:relative md:z-10 md:translate-x-0 ${
          sidebarOpen ? "translate-x-0" : "-translate-x-full"
        }`}
      >
        <div className="flex h-12 items-center justify-between px-2">
          <button
            className="flex items-center gap-2 rounded-lg px-2 py-2 text-sm font-semibold"
            onClick={startNewChat}
          >
            <span className="grid h-8 w-8 place-items-center rounded-lg bg-slate-950 text-white">
              <Bot className="h-4 w-4" />
            </span>
            Document AI
          </button>
          <button
            aria-label="Close sidebar"
            className="grid h-9 w-9 place-items-center rounded-lg text-slate-500 hover:bg-slate-200 md:hidden"
            onClick={() => setSidebarOpen(false)}
          >
            <X className="h-5 w-5" />
          </button>
        </div>

        <button
          className="mt-2 flex h-11 items-center gap-2 rounded-xl border border-slate-200 bg-white px-3 text-sm font-medium shadow-sm hover:bg-slate-50"
          onClick={startNewChat}
        >
          <Plus className="h-4 w-4" />
          New chat
        </button>

        <button className="mt-2 flex h-10 items-center gap-2 rounded-xl px-3 text-sm text-slate-600 hover:bg-slate-200/70">
          <Search className="h-4 w-4" />
          Search chats
        </button>

        <div className="mt-4 min-h-0 flex-1 overflow-y-auto">
          <p className="px-3 py-2 text-xs font-semibold text-slate-400">Today</p>
          <div className="space-y-1">
            {conversations.map((conversation) => (
              <div key={conversation.id} className="relative">
                {renamingConversation === conversation.id ? (
                  <div className="flex items-center gap-1 rounded-lg bg-white p-1">
                    <input
                      autoFocus
                      className="h-8 min-w-0 flex-1 rounded-md border border-indigo-300 px-2 text-sm outline-none"
                      value={renameValue}
                      onChange={(event) => setRenameValue(event.target.value)}
                      onKeyDown={(event) => {
                        if (event.key === "Enter") saveRename(conversation.id);
                        if (event.key === "Escape") setRenamingConversation(null);
                      }}
                    />
                    <button
                      aria-label="Save name"
                      className="grid h-8 w-8 place-items-center rounded-md hover:bg-slate-100"
                      onClick={() => saveRename(conversation.id)}
                    >
                      <Check className="h-4 w-4" />
                    </button>
                  </div>
                ) : (
                  <button
                    className={`flex h-10 w-full items-center justify-between rounded-lg px-3 text-left text-sm ${
                      activeConversation === conversation.id
                        ? "bg-white font-medium shadow-sm"
                        : "text-slate-600 hover:bg-slate-200/70"
                    }`}
                    onClick={() => selectConversation(conversation)}
                  >
                    <span className="truncate">{conversation.title}</span>
                    <span
                      role="button"
                      tabIndex={0}
                      aria-label="Chat options"
                      className="ml-2 grid h-7 w-7 shrink-0 place-items-center rounded-md opacity-70 hover:bg-slate-100"
                      onClick={(event) => {
                        event.stopPropagation();
                        setMenuConversation(
                          menuConversation === conversation.id
                            ? null
                            : conversation.id,
                        );
                      }}
                      onKeyDown={(event) => {
                        if (event.key === "Enter") {
                          event.stopPropagation();
                          setMenuConversation(conversation.id);
                        }
                      }}
                    >
                      <MoreHorizontal className="h-4 w-4" />
                    </span>
                  </button>
                )}

                {menuConversation === conversation.id && (
                  <div className="absolute right-0 top-9 z-20 w-36 rounded-lg border border-slate-200 bg-white p-1 shadow-lg">
                    <button
                      className="flex w-full items-center gap-2 rounded-md px-3 py-2 text-sm hover:bg-slate-100"
                      onClick={() => beginRename(conversation)}
                    >
                      <Pencil className="h-4 w-4" />
                      Rename
                    </button>
                    <button
                      className="flex w-full items-center gap-2 rounded-md px-3 py-2 text-sm text-red-600 hover:bg-red-50"
                      onClick={() => deleteConversation(conversation.id)}
                    >
                      <Trash2 className="h-4 w-4" />
                      Delete
                    </button>
                  </div>
                )}
              </div>
            ))}
          </div>
        </div>

        <button className="mt-3 flex h-12 items-center gap-3 rounded-xl px-2 text-left hover:bg-slate-200/70">
          <span className="grid h-9 w-9 place-items-center rounded-full bg-indigo-100 text-sm font-semibold text-indigo-700">
            UR
          </span>
          <span>
            <span className="block text-sm font-medium">Ujjwal Rajak</span>
            <span className="block text-xs text-slate-500">Personal workspace</span>
          </span>
        </button>
      </aside>

      <section className="flex min-w-0 flex-1 flex-col bg-white">
        <header className="flex h-16 shrink-0 items-center justify-between border-b border-slate-100 px-4 md:px-6">
          <div className="flex items-center gap-2">
            <button
              aria-label="Open sidebar"
              className="grid h-9 w-9 place-items-center rounded-lg text-slate-600 hover:bg-slate-100 md:hidden"
              onClick={() => setSidebarOpen(true)}
            >
              <Menu className="h-5 w-5" />
            </button>
            <button className="flex items-center gap-2 rounded-lg px-2 py-2 text-sm font-semibold hover:bg-slate-50">
              Document AI
              <ChevronDown className="h-4 w-4 text-slate-400" />
            </button>
          </div>
          <div className="flex items-center gap-2">
            <span
              className={`rounded-full px-2.5 py-1 text-xs font-medium ${
                backendStatus === "healthy"
                  ? "bg-emerald-50 text-emerald-700"
                  : backendStatus === "checking"
                    ? "bg-slate-100 text-slate-500"
                    : "bg-red-50 text-red-700"
              }`}
            >
              {backendStatus === "healthy"
                ? "Backend online"
                : backendStatus === "checking"
                  ? "Checking backend"
                  : "Backend offline"}
            </span>
            <button
              aria-label="More options"
              className="grid h-9 w-9 place-items-center rounded-lg text-slate-500 hover:bg-slate-100"
            >
              <MoreHorizontal className="h-5 w-5" />
            </button>
          </div>
        </header>

        <div className="flex-1 overflow-y-auto">
          {messages.length === 0 ? (
            <div className="mx-auto flex h-full max-w-3xl flex-col items-center justify-center px-5 text-center">
              <div className="mb-5 grid h-12 w-12 place-items-center rounded-2xl bg-slate-950 text-white">
                <Bot className="h-6 w-6" />
              </div>
              <h1 className="text-2xl font-semibold tracking-tight">
                What are we exploring?
              </h1>
              <p className="mt-2 max-w-md text-sm leading-6 text-slate-500">
                Ask questions, summarize documents, or compare multiple files.
              </p>
              <div className="mt-7 grid w-full gap-3 sm:grid-cols-3">
                {[
                  ["Summarize", "Create a quick document summary"],
                  ["Extract", "Find key names, dates and facts"],
                  ["Compare", "Compare information across files"],
                ].map(([title, description]) => (
                  <button
                    key={title}
                    className="rounded-xl border border-slate-200 p-4 text-left hover:border-slate-300 hover:bg-slate-50"
                    onClick={() => setDraft(`${title}: ${description}`)}
                  >
                    <span className="block text-sm font-semibold">{title}</span>
                    <span className="mt-1 block text-xs leading-5 text-slate-500">
                      {description}
                    </span>
                  </button>
                ))}
              </div>
            </div>
          ) : (
            <div className="mx-auto max-w-3xl space-y-6 px-5 py-8">
              {messages.map((message) => (
                <div
                  key={message.id}
                  className={`flex ${message.role === "user" ? "justify-end" : "justify-start"}`}
                >
                  {message.role === "assistant" && (
                    <span className="mr-3 mt-1 grid h-8 w-8 shrink-0 place-items-center rounded-full bg-slate-950 text-white">
                      <Bot className="h-4 w-4" />
                    </span>
                  )}
                  <div
                    className={`max-w-[85%] rounded-2xl px-4 py-3 text-sm leading-6 ${
                      message.role === "user"
                        ? "bg-slate-100 text-slate-900"
                        : "bg-white text-slate-700"
                    }`}
                  >
                    {message.content}
                  </div>
                </div>
              ))}
              {isGenerating && (
                <div className="flex items-center gap-3 text-sm text-slate-500">
                  <span className="grid h-8 w-8 place-items-center rounded-full bg-slate-950 text-white">
                    <Bot className="h-4 w-4" />
                  </span>
                  Thinking...
                  <button
                    className="rounded-md border border-slate-200 px-2 py-1 text-xs"
                    onClick={() => setIsGenerating(false)}
                  >
                    Stop
                  </button>
                </div>
              )}
            </div>
          )}
        </div>

        <div className="shrink-0 px-4 pb-4 md:px-6 md:pb-6">
          <form
            className="mx-auto max-w-3xl rounded-2xl border border-slate-200 bg-white p-2 shadow-[0_8px_30px_rgba(15,23,42,0.08)]"
            onSubmit={submitMessage}
          >
            {attachments.length > 0 && (
              <div className="flex flex-wrap gap-2 px-2 pt-1">
                {attachments.map((name) => (
                  <span
                    key={name}
                    className="flex items-center gap-2 rounded-lg border border-slate-200 bg-slate-50 px-2 py-1 text-xs"
                  >
                    <FileText className="h-3.5 w-3.5 text-indigo-600" />
                    <span className="max-w-48 truncate">{name}</span>
                    <button
                      type="button"
                      aria-label={`Remove ${name}`}
                      onClick={() =>
                        setAttachments((current) =>
                          current.filter((attachment) => attachment !== name),
                        )
                      }
                    >
                      <X className="h-3.5 w-3.5" />
                    </button>
                  </span>
                ))}
              </div>
            )}

            <textarea
              rows={2}
              value={draft}
              onChange={(event) => setDraft(event.target.value)}
              onKeyDown={(event) => {
                if (event.key === "Enter" && !event.shiftKey) {
                  event.preventDefault();
                  event.currentTarget.form?.requestSubmit();
                }
              }}
              placeholder="Ask about your documents..."
              className="max-h-32 min-h-14 w-full resize-none border-0 bg-transparent px-3 py-3 text-sm outline-none"
            />

            <div className="flex items-center justify-between">
              <div>
                <input
                  ref={fileInputRef}
                  className="hidden"
                  type="file"
                  accept=".pdf,.doc,.docx,.txt,.png,.jpg,.jpeg"
                  multiple
                  onChange={handleFiles}
                />
                <button
                  type="button"
                  aria-label="Attach files"
                  className="grid h-9 w-9 place-items-center rounded-lg text-slate-500 hover:bg-slate-100"
                  onClick={() => fileInputRef.current?.click()}
                >
                  <Upload className="h-5 w-5" />
                </button>
              </div>
              <button
                type="submit"
                aria-label="Send message"
                disabled={!draft.trim() && attachments.length === 0}
                className="grid h-9 w-9 place-items-center rounded-lg bg-slate-950 text-white disabled:bg-slate-200 disabled:text-slate-400"
              >
                <ArrowUp className="h-5 w-5" />
              </button>
            </div>
          </form>
          <p className="mt-2 text-center text-[11px] text-slate-400">
            Document AI can make mistakes. Check important information.
          </p>
        </div>
      </section>
    </main>
  );
}
