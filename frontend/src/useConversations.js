import { useCallback, useEffect, useState } from "react";
import { listConversations } from "./api.js";

// Keeps the sidebar's list of chats. New activity is added to the list straight away
// (the database save happens a moment later in the background, so we don't re-fetch).
export function useConversations() {
  const [conversations, setConversations] = useState([]);
  const [listError, setListError] = useState(false);

  useEffect(() => {
    let cancelled = false;
    listConversations()
      .then((rows) => { if (!cancelled) setConversations(rows); })
      .catch(() => { if (!cancelled) setListError(true); });
    return () => { cancelled = true; };
  }, []);

  // Call after every answered question: a new chat appears at the top (with the AI-written
  // title, or the question itself if there is none), an old one just moves to the top.
  const noteActivity = useCallback((id, newTitle) => {
    setConversations((current) => {
      const existing = current.find((chat) => chat.id === id);
      const entry = existing || { id, title: newTitle.split(/\s+/).join(" ").slice(0, 60) };
      return [{ ...entry, updated_at: new Date().toISOString() }, ...current.filter((chat) => chat.id !== id)];
    });
  }, []);

  const renameInList = useCallback((id, title) => {
    setConversations((current) => current.map((chat) => (chat.id === id ? { ...chat, title } : chat)));
  }, []);

  const removeFromList = useCallback((id) => {
    setConversations((current) => current.filter((chat) => chat.id !== id));
  }, []);

  return { conversations, listError, noteActivity, renameInList, removeFromList };
}
