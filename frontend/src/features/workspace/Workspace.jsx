import { useCallback, useEffect, useRef, useState } from "react";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import {
  BookOpen,
  Download,
  FileText,
  LogOut,
  MessageSquarePlus,
  Send,
  Trash2,
  UploadCloud,
} from "lucide-react";
import api from "../../lib/api";
import { useAuth } from "../auth/useAuth";
import { uploadDocument } from "./uploadDocument";
import { streamChatMessage } from "./streamMessage";

function documentStatus(document) {
  if (document.status === "uploading")
    return document.error_code ? "Upload rejected" : "Upload incomplete";
  if (document.status === "ready") return "Ready";
  if (document.status === "failed")
    return `Failed${document.error_code ? `: ${document.error_code}` : ""}`;
  return document.status === "processing" ? "Indexing" : "Queued";
}

export default function Workspace() {
  const { user, logout } = useAuth();
  const [documents, setDocuments] = useState([]);
  const [chats, setChats] = useState([]);
  const [activeChat, setActiveChat] = useState(null);
  const [messages, setMessages] = useState([]);
  const [selectedIds, setSelectedIds] = useState([]);
  const [question, setQuestion] = useState("");
  const [busy, setBusy] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [error, setError] = useState("");
  const fileInput = useRef(null);
  const messagesRef = useRef(null);
  const followMessages = useRef(true);

  useEffect(() => {
    const container = messagesRef.current;
    if (container && followMessages.current) container.scrollTop = container.scrollHeight;
  }, [messages]);

  const loadDocuments = useCallback(async () => {
    try {
      setDocuments(await api.get("/api/documents/"));
    } catch {
      setError("Could not load documents.");
    }
  }, []);
  const loadChats = useCallback(async () => {
    try {
      setChats(await api.get("/api/chat/sessions"));
    } catch {
      setError("Could not load chats.");
    }
  }, []);

  useEffect(() => {
    loadDocuments();
    loadChats();
    const timer = window.setInterval(loadDocuments, 5000);
    return () => window.clearInterval(timer);
  }, [loadDocuments, loadChats]);

  const openChat = async (chat) => {
    followMessages.current = true;
    setActiveChat(chat);
    setSelectedIds(chat.document_ids);
    setError("");
    try {
      setMessages(await api.get(`/api/chat/sessions/${chat.id}/messages`));
    } catch {
      setError("Could not load messages.");
    }
  };

  const newChat = () => {
    followMessages.current = true;
    setActiveChat(null);
    setMessages([]);
    setQuestion("");
    setSelectedIds([]);
    setError("");
  };

  const createChat = async () => {
    if (!selectedIds.length) {
      setError("Select at least one ready document.");
      return;
    }
    setBusy(true);
    setError("");
    try {
      const chat = await api.post("/api/chat/sessions", {
        title: "New chat",
        document_ids: selectedIds,
      });
      setChats((current) => [chat, ...current]);
      setActiveChat(chat);
      setMessages([]);
    } catch (failure) {
      setError(failure.response?.data?.detail || "Could not create chat.");
    } finally {
      setBusy(false);
    }
  };

  const saveSelection = async () => {
    if (!activeChat || !selectedIds.length) {
      setError("Select at least one ready document.");
      return;
    }
    setBusy(true);
    try {
      const chat = await api.put(
        `/api/chat/sessions/${activeChat.id}/documents`,
        { document_ids: selectedIds },
      );
      setActiveChat(chat);
      setChats((current) =>
        current.map((item) => (item.id === chat.id ? chat : item)),
      );
      setError("");
    } catch (failure) {
      setError(failure.response?.data?.detail || "Could not update documents.");
    } finally {
      setBusy(false);
    }
  };

  const upload = async (event) => {
    const files = Array.from(event.target.files || []);
    if (!files.length) return;
    setUploading(true);
    setError("");
    try {
      const { method } = await api.get("/api/documents/upload-method");
      for (const file of files) {
        try {
          await uploadDocument(file, method);
        } catch (failure) {
          setError(
            failure.response?.data?.detail || failure.message || `Could not upload ${file.name}.`,
          );
        }
      }
      await loadDocuments();
    } catch {
      setError("Could not prepare document upload.");
    } finally {
      if (fileInput.current) fileInput.current.value = "";
      setUploading(false);
    }
  };

  const retryDocument = async (document) => {
    try {
      await api.post(`/api/documents/${document.id}/retry`);
      await loadDocuments();
    } catch {
      setError("Could not retry indexing.");
    }
  };

  const downloadDocument = async (document) => {
    try {
      const { method } = await api.get("/api/documents/upload-method");
      if (method === "direct-s3") {
        const { download_url: url } = await api.get(`/api/documents/${document.id}/download-url`);
        window.location.assign(url);
        return;
      }
      const content = await api.get(`/api/documents/${document.id}/content`, { responseType: "blob" });
      const url = URL.createObjectURL(content);
      const link = window.document.createElement("a");
      link.href = url;
      link.download = document.original_filename;
      link.click();
      window.setTimeout(() => URL.revokeObjectURL(url), 1000);
    } catch (failure) {
      setError(failure.response?.data?.detail || "Could not download document.");
    }
  };

  const deleteDocument = async (document) => {
    if (!window.confirm(`Delete ${document.original_filename}?`)) return;
    try {
      await api.delete(`/api/documents/${document.id}`);
      setSelectedIds((current) => current.filter((id) => id !== document.id));
      await loadDocuments();
      await loadChats();
    } catch {
      setError("Could not delete document.");
    }
  };

  const sendMessage = async (event) => {
    event.preventDefault();
    if (!activeChat || !question.trim()) return;
    const text = question.trim();
    const sessionId = activeChat.id;
    followMessages.current = true;
    setQuestion("");
    setBusy(true);
    setError("");
    const optimistic = {
      id: `pending-${Date.now()}`,
      role: "user",
      content: text,
      citations: [],
    };
    const replyId = `reply-${Date.now()}`;
    setMessages((current) => [...current, optimistic, {
      id: replyId, role: "assistant", content: "", citations: [],
    }]);
    try {
      await streamChatMessage(sessionId, text,
        (delta) => setMessages((current) => current.map((item) =>
          item.id === replyId ? { ...item, content: item.content + delta } : item,
        )),
        (message) => setMessages((current) => current.map((item) =>
          item.id === replyId ? message : item,
        )),
      );
    } catch (failure) {
      setMessages((current) => current.filter((item) => item.id !== replyId));
      setError(failure.message || "Could not get an answer. Your question remains in the chat.");
    } finally {
      try {
        const updated = await api.get(`/api/chat/sessions/${sessionId}`);
        setActiveChat((current) => current?.id === sessionId ? updated : current);
        setChats((current) => current.map((chat) => chat.id === sessionId ? updated : chat));
      } catch {
        // The saved title will appear on the next chat-list load.
      }
      setBusy(false);
    }
  };

  const readyDocuments = documents.filter((item) => item.status === "ready");
  const selectionChanged =
    activeChat &&
    JSON.stringify([...selectedIds].sort()) !==
      JSON.stringify([...activeChat.document_ids].sort());

  return (
    <div className="app-shell">
      <aside className="sidebar">
        <div className="brand">
          <span className="brand-mark">G</span>
          <span>GenAI Stack</span>
        </div>
        <div className="sidebar-heading">
          <span>Chats</span>
          <button
            className="icon-button"
            onClick={newChat}
            title="New chat"
            aria-label="New chat"
          >
            <MessageSquarePlus size={19} />
          </button>
        </div>
        <div className="chat-list">
          {chats.length === 0 && <p className="muted small">No chats yet</p>}
          {chats.map((chat) => (
            <button
              key={chat.id}
              className={`chat-list-item ${activeChat?.id === chat.id ? "active" : ""}`}
              onClick={() => openChat(chat)}
            >
              {chat.title}
            </button>
          ))}
        </div>
        <div className="sidebar-footer">
          <span>{user?.email}</span>
          <button
            className="icon-button"
            onClick={logout}
            aria-label="Sign out"
            title="Sign out"
          >
            <LogOut size={18} />
          </button>
        </div>
      </aside>

      <main className="main-panel">
        <header className="topbar">
          <div>
            <p className="eyebrow">Source-grounded answers</p>
            <h1>{activeChat?.title || "Start a new chat"}</h1>
          </div>
          <span className="topbar-note">Answers include the evidence used</span>
        </header>
        {error && (
          <div className="error-banner" role="alert">
            {error}
            <button onClick={() => setError("")} aria-label="Dismiss">
              ×
            </button>
          </div>
        )}
        <section className="content-grid">
          <div className="conversation">
            {!activeChat ? (
              <div className="empty-chat">
                <BookOpen size={42} />
                <h2>Ask your documents</h2>
                <p>
                  Select one or more ready documents on the right, then create a
                  chat.
                </p>
                <button
                  className="button primary"
                  onClick={createChat}
                  disabled={busy || !selectedIds.length}
                >
                  Create chat
                </button>
              </div>
            ) : (
              <>
                <div className="messages" ref={messagesRef} onScroll={(event) => {
                  const element = event.currentTarget;
                  followMessages.current = element.scrollHeight - element.scrollTop - element.clientHeight < 96;
                }}>
                  {messages.length === 0 && (
                    <div className="empty-messages">
                      Ask a question about the selected documents. Answers will
                      show their sources here.
                    </div>
                  )}
                  {messages.map((message) => (
                    <article
                      key={message.id}
                      className={`message ${message.role}`}
                    >
                      <div className="message-role">
                        {message.role === "user" ? "You" : "GenAI Stack"}
                      </div>
                      {message.role === "assistant" ? (
                        <div className="message-markdown">
                          <ReactMarkdown remarkPlugins={[remarkGfm]} skipHtml>
                            {message.content || "Thinking…"}
                          </ReactMarkdown>
                        </div>
                      ) : <p>{message.content}</p>}
                      {message.citations?.length > 0 && (
                        <div className="citations">
                          <strong>Sources</strong>
                          {message.citations.map((citation) => (
                            <div key={citation.source_id} className="citation">
                              <span>
                                [{citation.source_id}] {citation.document_name}
                                {citation.page_number
                                  ? ` · page ${citation.page_number}`
                                  : ""}
                              </span>
                              <p>{citation.snippet}</p>
                            </div>
                          ))}
                        </div>
                      )}
                      {message.role === "assistant" && message.latency_ms != null && (
                        <div className="message-stats">
                          {message.model_name || "No model call"} · {(message.latency_ms / 1000).toFixed(1)}s
                          {message.input_tokens != null && message.output_tokens != null
                            ? ` · ${message.input_tokens + message.output_tokens} tokens`
                            : ""}
                        </div>
                      )}
                    </article>
                  ))}
                </div>
                <form className="composer" onSubmit={sendMessage}>
                  <input
                    value={question}
                    onChange={(e) => setQuestion(e.target.value)}
                    placeholder="Ask a question about these documents…"
                    maxLength={4000}
                    disabled={busy}
                  />
                  <button
                    className="button primary"
                    disabled={busy || !question.trim()}
                    aria-label="Send message"
                  >
                    <Send size={18} />
                  </button>
                </form>
              </>
            )}
          </div>

          <aside className="library-panel">
            <div className="library-header">
              <div>
                <p className="eyebrow">Your knowledge</p>
                <h2>Documents</h2>
              </div>
              <span className="count">{documents.length}</span>
            </div>
            <input
              ref={fileInput}
              type="file"
              accept=".pdf,.txt,.docx"
              multiple
              onChange={upload}
              hidden
            />
            <button
              className="upload-zone"
              onClick={() => fileInput.current?.click()}
              disabled={uploading}
            >
              <UploadCloud size={22} />
              <span>
                {uploading ? "Uploading…" : "Upload PDF, DOCX or TXT"}
              </span>
              <small>Up to 10 MB each</small>
            </button>
            <p className="section-label">SELECT FOR THIS CHAT</p>
            {documents.length === 0 && (
              <p className="muted small">Upload a document to get started.</p>
            )}
            <div className="document-list">
              {documents.map((document) => (
                <div key={document.id} className="document-row">
                  <label className="document-main">
                    <input
                      type="checkbox"
                      checked={selectedIds.includes(document.id)}
                      disabled={document.status !== "ready"}
                      onChange={() =>
                        setSelectedIds((current) =>
                          current.includes(document.id)
                            ? current.filter((id) => id !== document.id)
                            : [...current, document.id],
                        )
                      }
                    />
                    <FileText size={18} />
                    <span>
                      <strong title={document.original_filename}>
                        {document.original_filename}
                      </strong>
                      <small className={`status ${document.status}`}>
                        {documentStatus(document)}
                      </small>
                    </span>
                  </label>
                  <div className="document-actions">
                    {document.status !== "uploading" && (
                      <button
                        onClick={() => downloadDocument(document)}
                        title="Download document"
                        aria-label={`Download ${document.original_filename}`}
                      >
                        <Download size={15} />
                      </button>
                    )}
                    {document.status === "failed" && document.error_code !== "UploadRejected" && (
                      <button
                        onClick={() => retryDocument(document)}
                        title="Retry indexing"
                      >
                        Retry
                      </button>
                    )}
                    <button
                      onClick={() => deleteDocument(document)}
                      title="Delete document"
                      aria-label={`Delete ${document.original_filename}`}
                    >
                      <Trash2 size={15} />
                    </button>
                  </div>
                </div>
              ))}
            </div>
            {activeChat && selectionChanged && (
              <button
                className="button secondary selection-button"
                onClick={saveSelection}
                disabled={busy || !selectedIds.length}
              >
                Save selection
              </button>
            )}
            {!activeChat && readyDocuments.length > 0 && (
              <p className="muted small">
                Choose documents before creating a chat.
              </p>
            )}
          </aside>
        </section>
      </main>
    </div>
  );
}
