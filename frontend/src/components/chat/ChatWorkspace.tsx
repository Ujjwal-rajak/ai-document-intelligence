"use client";

import {
  ArrowUp,
  Bot,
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
import {
  checkBackendHealth,
  createConversation,
  deleteConversation as deleteConversationRequest,
  getConversation,
  listConversations,
  listDocuments,
  sendConversationMessage,
  uploadDocument,
  deleteDocument as deleteDocumentRequest,
  type ChatMessage,
  type Conversation,
  type DocumentRecord,
} from "@/lib/api";

type UploadTask = {
  id: string;
  filename: string;
  status: "uploading" | "processing" | "failed";
  progress: number;
  error?: string;
};

export default function ChatWorkspace() {
  const [backendStatus, setBackendStatus] = useState<
    "checking" | "healthy" | "unavailable"
  >("checking");
  const [sidebarOpen, setSidebarOpen] = useState(false);
  const [conversations, setConversations] = useState<Conversation[]>([]);
  const [activeConversationId, setActiveConversationId] = useState<string | null>(
    null,
  );
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [streamingContent, setStreamingContent] = useState<string | null>(null);
  const [streamingConversationId, setStreamingConversationId] = useState<
    string | null
  >(null);
  const [draft, setDraft] = useState("");
  const [documents, setDocuments] = useState<DocumentRecord[]>([]);
  const [documentsExpanded, setDocumentsExpanded] = useState(false);
  const [recentlyUploadedDocuments, setRecentlyUploadedDocuments] = useState<
    DocumentRecord[]
  >([]);
  const [uploadTasks, setUploadTasks] = useState<UploadTask[]>([]);
  const [deletingDocumentId, setDeletingDocumentId] = useState<string | null>(
    null,
  );
  const [menuConversation, setMenuConversation] = useState<string | null>(null);
  const [searchQuery, setSearchQuery] = useState("");
  const [isLoadingConversations, setIsLoadingConversations] = useState(true);
  const [isLoadingMessages, setIsLoadingMessages] = useState(false);
  const [isCreatingConversation, setIsCreatingConversation] = useState(false);
  const [deletingConversationId, setDeletingConversationId] = useState<
    string | null
  >(null);
  const [isSending, setIsSending] = useState(false);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);
  const fileInputRef = useRef<HTMLInputElement>(null);
  const activeConversationIdRef = useRef<string | null>(null);
  const conversationRequestRef = useRef<AbortController | null>(null);
  const sendingRef = useRef(false);

  useEffect(() => {
    const controller = new AbortController();

    async function loadConversations() {
      try {
        const loadedConversations = await listConversations(controller.signal);
        if (controller.signal.aborted) return;

        setConversations(loadedConversations);
        if (loadedConversations[0]) {
          await loadConversation(loadedConversations[0].id);
        }
      } catch (error) {
        if (!controller.signal.aborted) {
          setErrorMessage(
            error instanceof Error
              ? error.message
              : "Could not load conversations.",
          );
        }
      } finally {
        if (!controller.signal.aborted) setIsLoadingConversations(false);
      }
    }

    void loadConversations();

    return () => {
      controller.abort();
      conversationRequestRef.current?.abort();
    };
  }, []);

  useEffect(() => {
    const controller = new AbortController();

    async function loadHealth() {
      try {
        const healthy = await checkBackendHealth(controller.signal);
        if (!controller.signal.aborted) {
          setBackendStatus(healthy ? "healthy" : "unavailable");
        }
      } catch {
        if (!controller.signal.aborted) setBackendStatus("unavailable");
      }
    }

    void loadHealth();
    return () => controller.abort();
  }, []);

  useEffect(() => {
    const controller = new AbortController();

    async function loadDocuments() {
      try {
        const loadedDocuments = await listDocuments(controller.signal);
        if (!controller.signal.aborted) setDocuments(loadedDocuments);
      } catch (error) {
        if (!controller.signal.aborted) {
          setErrorMessage(
            error instanceof Error ? error.message : "Could not load documents.",
          );
        }
      }
    }

    void loadDocuments();
    return () => controller.abort();
  }, []);

  async function loadConversation(id: string) {
    conversationRequestRef.current?.abort();
    const controller = new AbortController();
    conversationRequestRef.current = controller;
    activeConversationIdRef.current = id;
    setActiveConversationId(id);
    setMessages([]);
    setStreamingContent(null);
    setStreamingConversationId(null);
    setIsLoadingMessages(true);
    setErrorMessage(null);

    try {
      const detail = await getConversation(id, controller.signal);
      if (controller.signal.aborted) return;
      setMessages(
        [...detail.messages].sort((first, second) => first.sequence - second.sequence),
      );
      setConversations((current) =>
        current.map((conversation) =>
          conversation.id === detail.id
            ? {
                ...conversation,
                title: detail.title,
                updated_at: detail.updated_at,
              }
            : conversation,
        ),
      );
    } catch (error) {
      if (!controller.signal.aborted) {
        setErrorMessage(
          error instanceof Error
            ? error.message
            : "Could not load this conversation.",
        );
      }
    } finally {
      if (!controller.signal.aborted) setIsLoadingMessages(false);
    }
  }

  async function startNewChat() {
    if (isCreatingConversation || isLoadingConversations) return;
    setIsCreatingConversation(true);
    setErrorMessage(null);

    try {
      const conversation = await createConversation();
      conversationRequestRef.current?.abort();
      activeConversationIdRef.current = conversation.id;
      setConversations((current) => [conversation, ...current]);
      setActiveConversationId(conversation.id);
      setMessages([]);
      setStreamingContent(null);
      setStreamingConversationId(null);
      setIsLoadingMessages(false);
      setDraft("");
      setSidebarOpen(false);
    } catch (error) {
      setErrorMessage(
        error instanceof Error ? error.message : "Could not create a chat.",
      );
    } finally {
      setIsCreatingConversation(false);
    }
  }

  function selectConversation(conversation: Conversation) {
    void loadConversation(conversation.id);
    setSidebarOpen(false);
  }

  async function deleteConversation(id: string) {
    setMenuConversation(null);
    setDeletingConversationId(id);
    setErrorMessage(null);

    try {
      await deleteConversationRequest(id);
      const remaining = conversations.filter(
        (conversation) => conversation.id !== id,
      );
      setConversations(remaining);

      if (activeConversationIdRef.current === id) {
        if (remaining[0]) {
          await loadConversation(remaining[0].id);
        } else {
          conversationRequestRef.current?.abort();
          activeConversationIdRef.current = null;
          setActiveConversationId(null);
          setMessages([]);
          setStreamingContent(null);
          setStreamingConversationId(null);
          setIsLoadingMessages(false);
        }
      }
    } catch (error) {
      setErrorMessage(
        error instanceof Error ? error.message : "Could not delete this chat.",
      );
    } finally {
      setDeletingConversationId(null);
    }
  }

  async function uploadFiles(files: File[]) {
    if (files.length === 0) return;

    setDocumentsExpanded(true);
    const uploadedDocuments: DocumentRecord[] = [];
    let uploadFailed = false;

    for (const file of files) {
      const taskId = crypto.randomUUID();
      setUploadTasks((current) => [
        ...current,
        {
          id: taskId,
          filename: file.name,
          status: "uploading",
          progress: 0,
        },
      ]);

      try {
        const document = await uploadDocument(file, (progress) => {
          setUploadTasks((current) =>
            current.map((task) =>
              task.id === taskId
                ? {
                    ...task,
                    progress,
                    status: progress >= 100 ? "processing" : "uploading",
                  }
                : task,
            ),
          );
        });
        setDocuments((current) => [
          document,
          ...current.filter((item) => item.id !== document.id),
        ]);
        uploadedDocuments.push(document);
        setUploadTasks((current) =>
          current.filter((task) => task.id !== taskId),
        );
      } catch (error) {
        uploadFailed = true;
        setUploadTasks((current) =>
          current.map((task) =>
            task.id === taskId
              ? {
                  ...task,
                  status: "failed",
                  error:
                    error instanceof Error
                      ? error.message
                      : "The PDF could not be uploaded.",
                }
              : task,
          ),
        );
      }
    }

    if (uploadedDocuments.length > 0 && !uploadFailed) {
      setRecentlyUploadedDocuments((current) => [
        ...uploadedDocuments,
        ...current.filter(
          (existing) =>
            !uploadedDocuments.some((uploaded) => uploaded.id === existing.id),
        ),
      ]);
      setDocumentsExpanded(false);
    }
  }

  function handleFiles(event: ChangeEvent<HTMLInputElement>) {
    const files = Array.from(event.target.files ?? []);
    event.target.value = "";
    void uploadFiles(files);
  }

  async function deleteDocument(document: DocumentRecord) {
    setDeletingDocumentId(document.id);
    setErrorMessage(null);

    try {
      await deleteDocumentRequest(document.id);
      setDocuments((current) =>
        current.filter((item) => item.id !== document.id),
      );
      setRecentlyUploadedDocuments((current) =>
        current.filter((item) => item.id !== document.id),
      );
    } catch (error) {
      setErrorMessage(
        error instanceof Error
          ? error.message
          : "Could not delete this document.",
      );
    } finally {
      setDeletingDocumentId(null);
    }
  }

  function dismissUpload(taskId: string) {
    setUploadTasks((current) => current.filter((task) => task.id !== taskId));
  }

  async function submitMessage(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const content = draft.trim();
    if (!content || sendingRef.current) return;

    setRecentlyUploadedDocuments([]);
    setDocumentsExpanded(false);
    sendingRef.current = true;
    setIsSending(true);
    setErrorMessage(null);
    let conversationId = activeConversationIdRef.current;
    let optimisticUserMessageId: string | null = null;

    try {
      if (!conversationId) {
        const conversation = await createConversation();
        conversationId = conversation.id;
        activeConversationIdRef.current = conversation.id;
        setActiveConversationId(conversation.id);
        setConversations((current) => [conversation, ...current]);
      }

      const timestamp = new Date().toISOString();
      const optimisticUserMessage: ChatMessage = {
        id: crypto.randomUUID(),
        conversation_id: conversationId,
        sequence:
          messages.reduce(
            (latest, message) => Math.max(latest, message.sequence),
            0,
          ) + 1,
        role: "user",
        content,
        created_at: timestamp,
        updated_at: timestamp,
        sources: [],
      };
      optimisticUserMessageId = optimisticUserMessage.id;
      if (activeConversationIdRef.current === conversationId) {
        setMessages((current) => [...current, optimisticUserMessage]);
        setStreamingConversationId(conversationId);
        setStreamingContent("");
      }

      const response = await sendConversationMessage(
        conversationId,
        content,
        (token) => {
          if (activeConversationIdRef.current !== conversationId) return;
          setStreamingConversationId(conversationId);
          setStreamingContent((current) => `${current ?? ""}${token}`);
        },
      );
      if (activeConversationIdRef.current === conversationId) {
        setMessages((current) =>
          [
            ...current.filter(
              (message) => message.id !== optimisticUserMessage.id,
            ),
            response.user_message,
            response.assistant_message,
          ].sort((first, second) => first.sequence - second.sequence),
        );
        setStreamingContent(null);
        setStreamingConversationId(null);
      }
      setConversations((current) =>
        current
          .map((conversation) =>
            conversation.id === conversationId
              ? {
                  ...conversation,
                  updated_at: response.assistant_message.created_at,
                }
              : conversation,
          )
          .sort((first, second) =>
            second.updated_at.localeCompare(first.updated_at),
          ),
      );
      setDraft("");
    } catch (error) {
      if (
        conversationId &&
        activeConversationIdRef.current === conversationId
      ) {
        if (optimisticUserMessageId) {
          setMessages((current) =>
            current.filter(
              (message) => message.id !== optimisticUserMessageId,
            ),
          );
        }
        setStreamingContent(null);
        setStreamingConversationId(null);
      }
      setErrorMessage(
        error instanceof Error ? error.message : "Could not send this message.",
      );
    } finally {
      sendingRef.current = false;
      setIsSending(false);
    }
  }

  const filteredConversations = conversations.filter((conversation) =>
    (conversation.title ?? "")
      .toLowerCase()
      .includes(searchQuery.trim().toLowerCase()),
  );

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
        className={`fixed inset-y-0 left-0 z-30 flex w-70 flex-col border-r border-slate-200 bg-[#f1f3f5] p-3 transition-transform md:relative md:z-10 md:translate-x-0 ${
          sidebarOpen ? "translate-x-0" : "-translate-x-full"
        }`}
      >
        <div className="flex h-12 items-center justify-between px-2">
          <button
            className="flex items-center gap-2 rounded-lg px-2 py-2 text-sm font-semibold"
            onClick={startNewChat}
            disabled={isCreatingConversation || isLoadingConversations}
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
          disabled={isCreatingConversation}
        >
          <Plus className="h-4 w-4" />
          {isCreatingConversation ? "Creating..." : "New chat"}
        </button>

        <label className="mt-2 flex h-10 items-center gap-2 rounded-xl px-3 text-sm text-slate-600 hover:bg-slate-200/70">
          <Search className="h-4 w-4" />
          <input
            aria-label="Search chats"
            className="min-w-0 flex-1 bg-transparent outline-none placeholder:text-slate-500"
            placeholder="Search chats"
            value={searchQuery}
            onChange={(event) => setSearchQuery(event.target.value)}
          />
        </label>

        <div className="mt-4 min-h-0 flex-1 overflow-y-auto">
          <p className="px-3 py-2 text-xs font-semibold text-slate-400">Today</p>
          <div className="space-y-1">
            {isLoadingConversations && (
              <p className="px-3 py-2 text-sm text-slate-500">
                Loading conversations...
              </p>
            )}
            {!isLoadingConversations && filteredConversations.length === 0 && (
              <p className="px-3 py-2 text-sm text-slate-500">
                {conversations.length === 0
                  ? "No conversations yet."
                  : "No conversations match your search."}
              </p>
            )}
            {filteredConversations.map((conversation) => (
              <div
                key={conversation.id}
                className={`relative flex items-center rounded-lg ${
                  activeConversationId === conversation.id
                    ? "bg-white shadow-sm"
                    : "hover:bg-slate-200/70"
                }`}
              >
                <button
                  className="flex h-10 min-w-0 flex-1 items-center px-3 text-left text-sm font-medium disabled:opacity-50"
                  onClick={() => selectConversation(conversation)}
                  disabled={Boolean(deletingConversationId)}
                >
                  <span className="truncate">
                    {conversation.title || "Untitled conversation"}
                  </span>
                </button>
                <button
                    aria-label="Chat options"
                  className="mr-1 grid h-7 w-7 shrink-0 place-items-center rounded-md opacity-70 hover:bg-slate-100"
                  onClick={() =>
                    setMenuConversation(
                      menuConversation === conversation.id
                        ? null
                        : conversation.id,
                    )
                  }
                >
                  <MoreHorizontal className="h-4 w-4" />
                </button>

                {menuConversation === conversation.id && (
                  <div className="absolute right-0 top-9 z-20 w-36 rounded-lg border border-slate-200 bg-white p-1 shadow-lg">
                    <button
                      className="flex w-full cursor-not-allowed items-center gap-2 rounded-md px-3 py-2 text-sm text-slate-400"
                      disabled
                      title="Conversation renaming is not available yet."
                    >
                      <Pencil className="h-4 w-4" />
                      Rename
                    </button>
                    <button
                      className="flex w-full items-center gap-2 rounded-md px-3 py-2 text-sm text-red-600 hover:bg-red-50 disabled:opacity-50"
                      onClick={() => deleteConversation(conversation.id)}
                      disabled={Boolean(deletingConversationId)}
                    >
                      <Trash2 className="h-4 w-4" />
                      {deletingConversationId === conversation.id
                        ? "Deleting..."
                        : "Delete"}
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

        {errorMessage && (
          <div
            role="alert"
            className="flex items-center justify-between gap-3 border-b border-red-100 bg-red-50 px-4 py-3 text-sm text-red-700 md:px-6"
          >
            <span>{errorMessage}</span>
            <button
              aria-label="Dismiss error"
              className="shrink-0 rounded p-1 hover:bg-red-100"
              onClick={() => setErrorMessage(null)}
            >
              <X className="h-4 w-4" />
            </button>
          </div>
        )}

        <div className="flex-1 overflow-y-auto">
          {isLoadingMessages ? (
            <div className="flex h-full items-center justify-center text-sm text-slate-500">
              Loading conversation...
            </div>
          ) : messages.length === 0 ? (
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
                  {message.role !== "user" && (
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
                    <p className="whitespace-pre-wrap">{message.content}</p>
                  </div>
                </div>
              ))}
              {isSending &&
                streamingConversationId === activeConversationId && (
                <div className="flex items-center gap-3 text-sm text-slate-500">
                  <span className="grid h-8 w-8 place-items-center rounded-full bg-slate-950 text-white">
                    <Bot className="h-4 w-4" />
                  </span>
                  <p aria-live="polite" className="whitespace-pre-wrap">
                    {streamingContent ||
                      "Searching documents and generating an answer..."}
                  </p>
                </div>
              )}
            </div>
          )}
        </div>

        <div className="shrink-0 px-4 pb-4 md:px-6 md:pb-6">
          {recentlyUploadedDocuments.length > 0 && (
            <div
              aria-label="Recently uploaded documents"
              aria-live="polite"
              className="relative z-10 mx-auto mb-2 flex max-w-3xl flex-wrap gap-2"
            >
              {recentlyUploadedDocuments.map((document) => (
                <div
                  key={document.id}
                  className="flex max-w-full items-center gap-2 rounded-full border border-indigo-100 bg-white px-3 py-2 text-xs shadow-lg shadow-slate-200/60"
                >
                  <FileText className="h-4 w-4 shrink-0 text-indigo-600" />
                  <span className="max-w-56 truncate font-medium text-slate-700">
                    {document.filename}
                  </span>
                  <span className="rounded-full bg-emerald-50 px-2 py-0.5 text-[10px] font-medium text-emerald-700">
                    Ready
                  </span>
                  <button
                    type="button"
                    aria-label={`Delete ${document.filename}`}
                    className="rounded-full p-1 text-slate-400 hover:bg-red-50 hover:text-red-600 disabled:opacity-50"
                    onClick={() => void deleteDocument(document)}
                    disabled={Boolean(deletingDocumentId)}
                  >
                    <X className="h-3.5 w-3.5" />
                  </button>
                </div>
              ))}
            </div>
          )}
          {documentsExpanded &&
            (uploadTasks.length > 0 || documents.length > 0) && (
              <section
                aria-label="Uploaded documents"
                id="uploaded-documents-content"
                className="mx-auto mb-2 max-h-40 max-w-3xl overflow-y-auto rounded-xl border border-slate-200 bg-slate-50 p-2"
              >
                <div className="flex items-center justify-between px-2 pb-1">
                  <p className="text-xs font-semibold text-slate-500">
                    Documents ({documents.length})
                  </p>
                  <button
                    type="button"
                    className="flex items-center gap-1 rounded px-2 py-1 text-xs text-slate-600 hover:bg-slate-200"
                    onClick={() => setDocumentsExpanded(false)}
                  >
                    Hide
                    <ChevronDown className="h-3.5 w-3.5 rotate-180" />
                  </button>
                </div>
                {uploadTasks.map((task) => (
                  <div
                    key={task.id}
                    className="flex items-center gap-2 rounded-lg px-2 py-1.5 text-xs"
                  >
                    <FileText className="h-4 w-4 shrink-0 text-indigo-600" />
                    <span className="min-w-0 flex-1 truncate">
                      {task.filename}
                    </span>
                    {task.status === "failed" ? (
                      <>
                        <span className="max-w-48 truncate text-red-600">
                          {task.error}
                        </span>
                        <button
                          type="button"
                          aria-label={`Dismiss ${task.filename} upload error`}
                          className="rounded p-1 hover:bg-slate-200"
                          onClick={() => dismissUpload(task.id)}
                        >
                          <X className="h-3.5 w-3.5" />
                        </button>
                      </>
                    ) : (
                      <>
                        <span className="text-slate-500">
                          {task.status === "processing"
                            ? "Processing PDF..."
                            : `Uploading ${task.progress}%`}
                        </span>
                        <progress
                          aria-label={`${task.filename} upload progress`}
                          className="h-2 w-16"
                          max={100}
                          value={task.progress}
                        />
                      </>
                    )}
                  </div>
                ))}
                {documents.map((document) => (
                  <div
                    key={document.id}
                    className="flex items-center gap-2 rounded-lg px-2 py-1.5 text-xs"
                  >
                    <FileText className="h-4 w-4 shrink-0 text-indigo-600" />
                    <span className="min-w-0 flex-1 truncate">
                      {document.filename}
                    </span>
                    <span className="text-slate-500">
                      {document.processing_status}
                    </span>
                    <button
                      type="button"
                      aria-label={`Delete ${document.filename}`}
                      className="rounded p-1 text-slate-500 hover:bg-red-50 hover:text-red-600 disabled:opacity-50"
                      onClick={() => void deleteDocument(document)}
                      disabled={Boolean(deletingDocumentId)}
                    >
                      <Trash2 className="h-3.5 w-3.5" />
                    </button>
                  </div>
                ))}
                {documents.length > 0 && (
                  <p className="px-2 pt-1 text-[11px] text-slate-500">
                    Ask a question to get an answer grounded in these documents.
                  </p>
                )}
              </section>
            )}
          <form
            className="mx-auto max-w-3xl rounded-2xl border border-slate-200 bg-white p-2 shadow-[0_8px_30px_rgba(15,23,42,0.08)]"
            onSubmit={submitMessage}
          >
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
              <div className="flex items-center gap-1">
                <input
                  ref={fileInputRef}
                  className="hidden"
                  type="file"
                  accept=".pdf,application/pdf"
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
                {(documents.length > 0 || uploadTasks.length > 0) && (
                  <button
                    type="button"
                    aria-label={`Manage uploads and documents (${
                      documents.length + uploadTasks.length
                    })`}
                    aria-expanded={documentsExpanded}
                    aria-controls="uploaded-documents-content"
                    className={`relative grid h-9 w-9 place-items-center rounded-lg ${
                      documentsExpanded
                        ? "bg-indigo-50 text-indigo-700"
                        : "text-slate-500 hover:bg-slate-100"
                    }`}
                    onClick={() =>
                      setDocumentsExpanded((expanded) => !expanded)
                    }
                  >
                    <FileText className="h-5 w-5" />
                    <span className="absolute -right-1 -top-1 grid h-4 min-w-4 place-items-center rounded-full bg-indigo-600 px-1 text-[9px] font-semibold text-white">
                      {documents.length + uploadTasks.length}
                    </span>
                  </button>
                )}
              </div>
              <button
                type="submit"
                aria-label="Send message"
                disabled={!draft.trim() || isSending || isLoadingMessages}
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
