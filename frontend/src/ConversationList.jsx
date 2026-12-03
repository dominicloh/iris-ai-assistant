import { useEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";

// A small pop-up window. Esc or a click on the dark background closes it.
function Dialog({ title, onClose, children }) {
  useEffect(() => {
    const onKey = (event) => { if (event.key === "Escape") onClose(); };
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, [onClose]);
  return createPortal(
    <div className="dialog-backdrop" onMouseDown={(event) => { if (event.target === event.currentTarget) onClose(); }}>
      <div className="dialog" role="dialog" aria-modal="true" aria-label={title}>
        <h2>{title}</h2>
        {children}
      </div>
    </div>,
    document.body,
  );
}

function RenameDialog({ chat, onSave, onClose }) {
  const [draft, setDraft] = useState(chat.title);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const inputRef = useRef(null);
  useEffect(() => { inputRef.current?.select(); }, []);

  const clean = draft.split(/\s+/).join(" ").trim();
  const canSave = clean.length > 0 && clean !== chat.title && !busy;

  async function submit(event) {
    event.preventDefault();
    if (!canSave) return;
    setBusy(true);
    setError("");
    try {
      await onSave(chat.id, clean);
      onClose();
    } catch (problem) {
      setError(problem.message);
      setBusy(false);
    }
  }

  return (
    <Dialog title="Rename chat" onClose={onClose}>
      <form onSubmit={submit}>
        <input ref={inputRef} className="dialog-input" value={draft} maxLength={100} autoFocus
               onChange={(event) => setDraft(event.target.value)} aria-label="Chat name" />
        {error && <p className="dialog-error" role="alert">{error}</p>}
        <div className="dialog-actions">
          <button type="button" className="dialog-secondary" onClick={onClose}>Cancel</button>
          <button type="submit" className="dialog-primary" disabled={!canSave}>{busy ? "Saving..." : "Save"}</button>
        </div>
      </form>
    </Dialog>
  );
}

function DeleteDialog({ chat, onDelete, onClose }) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  async function confirm() {
    setBusy(true);
    setError("");
    try {
      await onDelete(chat.id);
      onClose();
    } catch (problem) {
      setError(problem.message);
      setBusy(false);
    }
  }

  return (
    <Dialog title="Delete chat?" onClose={onClose}>
      <p className="dialog-text">
        This will permanently delete <strong>{chat.title}</strong> and all of its messages. This can&apos;t be undone.
      </p>
      {error && <p className="dialog-error" role="alert">{error}</p>}
      <div className="dialog-actions">
        {/* Cancel gets the focus, so pressing Enter by accident does not delete anything. */}
        <button type="button" className="dialog-secondary" onClick={onClose} autoFocus>Cancel</button>
        <button type="button" className="dialog-danger" onClick={confirm} disabled={busy}>{busy ? "Deleting..." : "Delete"}</button>
      </div>
    </Dialog>
  );
}

export default function ConversationList({ conversations, listError, activeId, onOpen, onDelete, onRename }) {
  const [menu, setMenu] = useState(null);      // { chat, top, left } while the "..." menu is open
  const [dialog, setDialog] = useState(null);  // { kind: "rename" | "delete", chat }

  // Close the menu on any outside click, Escape, or resize.
  useEffect(() => {
    if (!menu) return undefined;
    const close = (event) => {
      if (event.type === "keydown" && event.key !== "Escape") return;
      if (event.type === "mousedown" && event.target.closest(".convo-menu")) return;
      setMenu(null);
    };
    document.addEventListener("mousedown", close);
    document.addEventListener("keydown", close);
    window.addEventListener("resize", close);
    return () => {
      document.removeEventListener("mousedown", close);
      document.removeEventListener("keydown", close);
      window.removeEventListener("resize", close);
    };
  }, [menu]);

  function openMenu(event, chat) {
    event.stopPropagation();
    if (menu?.chat.id === chat.id) { setMenu(null); return; }
    const box = event.currentTarget.getBoundingClientRect();
    const menuHeight = 96;
    const top = box.bottom + menuHeight > window.innerHeight ? box.top - menuHeight - 4 : box.bottom + 4;
    setMenu({ chat, top, left: Math.max(8, box.right - 160) });
  }

  function choose(kind) {
    setDialog({ kind, chat: menu.chat });
    setMenu(null);
  }

  if (listError) return <p className="convo-empty">Couldn&apos;t load your chats. Refresh to try again.</p>;

  return (
    <>
      {conversations.length === 0 ? <p className="convo-empty">Your chats will appear here.</p> : (
        <nav className="convo-list" aria-label="Your chats">
          {conversations.map((chat) => (
            <div key={chat.id} className={`convo-item ${chat.id === activeId ? "convo-active" : ""} ${menu?.chat.id === chat.id ? "convo-menu-open" : ""}`}>
              <button className="convo-open" onClick={() => onOpen(chat.id)} title={chat.title}>{chat.title}</button>
              <button className="convo-more" onClick={(event) => openMenu(event, chat)} aria-label={`Options for chat: ${chat.title}`} aria-haspopup="menu">&hellip;</button>
            </div>
          ))}
        </nav>
      )}

      {menu && createPortal(
        <div className="convo-menu" role="menu" style={{ top: menu.top, left: menu.left }}>
          <button role="menuitem" onClick={() => choose("rename")}>Rename</button>
          <button role="menuitem" className="convo-menu-danger" onClick={() => choose("delete")}>Delete</button>
        </div>,
        document.body,
      )}

      {dialog?.kind === "rename" && <RenameDialog chat={dialog.chat} onSave={onRename} onClose={() => setDialog(null)} />}
      {dialog?.kind === "delete" && <DeleteDialog chat={dialog.chat} onDelete={onDelete} onClose={() => setDialog(null)} />}
    </>
  );
}
