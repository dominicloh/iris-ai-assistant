import { useEffect, useRef, useState } from "react";
import { supabase } from "./supabaseClient.js";
import ConversationList from "./ConversationList.jsx";
import AnswerImages from "./AnswerImages.jsx";
import { deleteConversation, loadConversation, renameConversation } from "./api.js";
import { useConversations } from "./useConversations.js";

const examples = [
  "The scale reads high after calibration. What should I check?",
  "The PPG waveform has no clear pulses. What should I check?",
  "The printer did not produce a receipt. What should I check?",
];

function IrisMark({ small = false }) {
  return (
    <span className={small ? "iris-mark iris-mark-small" : "iris-mark"} aria-hidden="true">
      <img src="/iris-logo.png" alt="" />
    </span>
  );
}

function ArrowIcon() {
  return <svg viewBox="0 0 24 24" fill="none" aria-hidden="true"><path d="M12 18V6m0 0-5 5m5-5 5 5" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" /></svg>;
}

function PlusIcon() {
  return <svg viewBox="0 0 24 24" fill="none" aria-hidden="true"><path d="M12 5v14M5 12h14" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" /></svg>;
}

function EmphasizedText({ text }) {
  return String(text || "").split(/(\*\*[^*]+\*\*|`[^`\n]+`)/g).map((part, index) => {
    if (part.startsWith("**") && part.endsWith("**")) return <strong key={index}>{part.slice(2, -2)}</strong>;
    if (part.length > 2 && part.startsWith("`") && part.endsWith("`")) {
      // Each word of a command is one unit, so a line break can only happen between words.
      const words = part.slice(1, -1).split(/(\s+)/).map((piece, i) =>
        piece === "" || /^\s+$/.test(piece) ? piece : <span className="iris-token" key={i}>{piece}</span>);
      return <code className="iris-command" key={index}>{words}</code>;
    }
    return part;
  });
}

// Numbered lines in a reply ("1. ..." or "2) ...") become one list: the numbers share a column
// and a wrapped line lines up under the text.
function AnswerText({ text }) {
  const lines = String(text || "").split("\n");
  const stepOf = (line) => {
    const match = (line || "").match(/^\s*(\d{1,2})[.)]\s+(.+)$/);
    return match ? { number: match[1], body: match[2] } : null;
  };
  const blocks = [];
  for (let i = 0; i < lines.length; i++) {
    const step = stepOf(lines[i]);
    const last = blocks[blocks.length - 1];
    if (step) {
      if (last && last.type === "steps") last.items.push(step);
      else blocks.push({ type: "steps", items: [step] });
    } else if (lines[i].trim() === "" && last && last.type === "steps") {
      // A blank line between two numbered lines keeps them in the same list.
      let next = i + 1;
      while (next < lines.length && lines[next].trim() === "") next++;
      if (next < lines.length && stepOf(lines[next])) continue;
      blocks.push({ type: "text", lines: [lines[i]] });
    } else if (last && last.type === "text") last.lines.push(lines[i]);
    else blocks.push({ type: "text", lines: [lines[i]] });
  }
  return blocks.map((block, index) => {
    if (block.type === "steps") {
      return (
        <div className="iris-steps" key={index}>
          {block.items.map((item, n) => (
            <div className="iris-step" key={n}>
              <span className="iris-step-number">{item.number}.</span>
              <span className="iris-step-body"><EmphasizedText text={item.body} /></span>
            </div>
          ))}
        </div>
      );
    }
    const joined = block.lines.join("\n").replace(/^\n+|\n+$/g, "");
    return joined ? <div key={index}><EmphasizedText text={joined} /></div> : null;
  });
}

function AssistantAnswer({ message }) {
  const isRecord = message.answerType === "record_based";
  const style = message.replyStyle || "initial_checks";
  const points = message.recordPoints || [];
  const suggestions = message.suggestions || [];
  const List = style === "walkthrough" ? "ol" : "ul";
  return (
    <>
      {isRecord && points.length > 0 && style !== "follow_up" && style !== "escalation" && style !== "walkthrough" &&
        <div className="answer-heading">From the practice record</div>}
      <div className={message.error ? "message-text message-error" : "message-text"}>
        <AnswerText text={message.text} />
      </div>
      {isRecord && points.length > 0 && <List className="record-points">
        {points.map((point, index) => <li key={index}><EmphasizedText text={point} /></li>)}
      </List>}
      {isRecord && <AnswerImages images={message.images} />}
      {isRecord && suggestions.length > 0 && <div className="ai-possibilities">
        <div className="answer-heading">Other possibilities · AI suggestions</div>
        <p>These are general ideas, not verified by the practice record or confirmed causes.</p>
        <ul>{suggestions.map((idea, index) => <li key={index}><EmphasizedText text={idea} /></li>)}</ul>
        {message.followUpQuestion && <p className="follow-up-question"><EmphasizedText text={message.followUpQuestion} /></p>}
      </div>}
      {message.followUpQuestion && (!isRecord || suggestions.length === 0) &&
        <p className="follow-up-question"><EmphasizedText text={message.followUpQuestion} /></p>}
    </>
  );
}

export default function App({ session }) {
  const [messages, setMessages] = useState([]);
  const [question, setQuestion] = useState("");
  const [loading, setLoading] = useState(false);
  const [sidebarOpen, setSidebarOpen] = useState(false);
  const [conversationId, setConversationId] = useState(null);
  const { conversations, listError, noteActivity, renameInList, removeFromList } = useConversations();
  const endRef = useRef(null);
  const inputRef = useRef(null);

  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, loading]);

  async function sendQuestion(text) {
    const trimmed = text.trim();
    if (!trimmed || loading) return;

    const history = messages.filter((message) => !message.error).slice(-16).map((message) => ({
      role: message.role,
      content: message.role === "assistant"
        ? [message.text, ...(message.recordPoints || [])].join(" ")
        : message.text,
    }));
    setQuestion("");
    setMessages((current) => [...current, { role: "user", text: trimmed }]);
    setLoading(true);

    try {
      const { data: tokenData } = await supabase.auth.getSession();
const token = tokenData.session?.access_token;
if (!token) { await supabase.auth.signOut(); return; }
const response = await fetch("/api/chat", {
        method: "POST",
        headers: { "Content-Type": "application/json", Authorization: `Bearer ${token}` },
        body: JSON.stringify({ question: trimmed, history, conversation_id: conversationId }),
      });
      if (response.status === 401) { await supabase.auth.signOut(); return; }
if (!response.ok) {
        const problem = await response.json().catch(() => ({}));
        throw new Error(problem.detail || "The server could not answer this question.");
      }
      const data = await response.json();
      if (data.conversation_id) {
        setConversationId(data.conversation_id);
        noteActivity(data.conversation_id, data.title || trimmed);
      }
      setMessages((current) => [...current, {
        role: "assistant",
        text: data.answer,
        sources: data.sources || [],
        answerType: data.answer_type,
        replyStyle: data.reply_style,
        recordPoints: data.record_points || [],
        suggestions: data.suggestions || [],
        followUpQuestion: data.follow_up_question || "",
        images: data.images || [],
      }]);
    } catch (error) {
      setMessages((current) => [...current, {
        role: "assistant",
        text: error instanceof TypeError
          ? "Cannot reach the Python backend. Check that it is running."
          : error.message,
        error: true,
      }]);
    } finally {
      setLoading(false);
      inputRef.current?.focus();
    }
  }

  function handleSubmit(event) {
    event.preventDefault();
    sendQuestion(question);
  }

  async function openConversation(id) {
    if (loading || id === conversationId) return;
    setSidebarOpen(false);
    try {
      setMessages(await loadConversation(id));
      setConversationId(id);
    } catch (error) {
      setMessages([{ role: "assistant", text: "Could not open that chat. " + error.message, error: true }]);
    }
  }

  async function renameChat(id, title) {
    await renameConversation(id, title); // throws on failure; the rename window shows the problem
    renameInList(id, title);
  }

  async function deleteChat(id) {
    
    try {
      await deleteConversation(id);
      removeFromList(id);
      if (id === conversationId) startNewChat();
    } catch (error) {
      throw error; // the confirmation window shows the problem
    }
  }

  function startNewChat() {
    setMessages([]);
    setConversationId(null);
    setQuestion("");
    setSidebarOpen(false);
    inputRef.current?.focus();
  }

  return (
    <div className="app-shell">
      {sidebarOpen && <button className="mobile-scrim" aria-label="Close menu" onClick={() => setSidebarOpen(false)} />}
      <aside className={`sidebar ${sidebarOpen ? "sidebar-open" : ""}`}>
        <div className="sidebar-top">
          <div className="brand"><IrisMark /><span>Iris<span className="brand-period">.</span></span></div>
          <button className="new-chat" onClick={startNewChat}><PlusIcon /> New chat</button>
          <div className="sidebar-label">RECENT CHATS</div>
          <ConversationList conversations={conversations} listError={listError} activeId={conversationId} onOpen={openConversation} onDelete={deleteChat} onRename={renameChat} />
        </div>
        <div className="sidebar-bottom">
          <div className="practice-note"><span className="note-sparkle">✳</span><strong>Practice workspace</strong><span>Answers come from the Iris knowledge base.</span></div>
          <div className="sidebar-footer"><span className="avatar">{(session.user.email || "I")[0].toUpperCase()}</span><span>{session.user.email}<small>Signed in</small></span><button className="sign-out" onClick={() => supabase.auth.signOut()}>Sign out</button></div>
        </div>
      </aside>

      <main className="main-panel">
        <header className="topbar">
          <button className="menu-button" onClick={() => setSidebarOpen(true)} aria-label="Open menu">☰</button>
          <span className="top-tag"><span /> Prototype</span>
        </header>

        <div className="chat-scroll">
          {messages.length === 0 ? (
            <section className="welcome">
              <p className="eyebrow">YOUR ENGINEERING COMPANION</p>
              <h1>What can I help you with <em>today?</em></h1>
              <p className="welcome-description">Ask about a troubleshooting situation. Iris will help you find a starting point in the practice knowledge base.</p>
              <div className="suggestions">
                {examples.map((example, index) => (
                  <button key={example} onClick={() => sendQuestion(example)} className="suggestion">
                    <span className="suggestion-icon">{["◎", "∿", "▣"][index]}</span>
                    <span>{example}</span>
                    <span className="suggestion-arrow">↗</span>
                  </button>
                ))}
              </div>
            </section>
          ) : (
            <section className="conversation" aria-label="Conversation">
              <div className="conversation-date">Current conversation</div>
              {messages.map((message, index) => (
                <article key={index} className={`message message-${message.role}`}>
                  {message.role === "assistant" && <IrisMark small />}
                  <div className="message-body">
                    {message.role === "assistant" && <div className="message-author">Iris <span>· {message.answerType === "record_based" ? "Knowledge base" : message.answerType === "general" ? "General answer" : message.answerType === "insufficient" ? "Insufficient records" : "Status"}</span></div>}
                    {message.role === "assistant" ? <AssistantAnswer message={message} /> : <div className="message-text">{message.text}</div>}
                    {message.sources?.length > 0 && <details className="sources">
                      <summary>View practice sources</summary>
                      <div className="source-list">{message.sources.map((source) => <span className="source-pill" key={source}>{source}</span>)}</div>
                    </details>}
                  </div>
                </article>
              ))}
              {loading && <div className="thinking"><IrisMark small /><span>Searching the practice knowledge base<span className="thinking-dots">...</span></span></div>}
              <div ref={endRef} />
            </section>
          )}
        </div>

        <div className="composer-area">
          <form className="composer" onSubmit={handleSubmit}>
            <textarea ref={inputRef} value={question} onChange={(event) => setQuestion(event.target.value)} onKeyDown={(event) => { if (event.key === "Enter" && !event.shiftKey) { event.preventDefault(); handleSubmit(event); } }} placeholder="Ask Iris about a troubleshooting issue..." aria-label="Your question" rows="1" disabled={loading} />
            <div className="composer-bottom"><button aria-label="Send message" type="submit" disabled={!question.trim() || loading}><ArrowIcon /></button></div>
          </form>
          <p className="disclaimer">Iris is a learning prototype. Verify any troubleshooting guidance before acting.</p>
        </div>
      </main>
    </div>
  );
}
