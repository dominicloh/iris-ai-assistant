// Calls to the Iris backend for saved conversations. Each one sends the signed-in user's token.
import { supabase } from "./supabaseClient.js";

async function authedFetch(path, options = {}) {
  // getSession() hands back a fresh token (the library refreshes it when it is about to expire).
  const { data } = await supabase.auth.getSession();
  const token = data.session?.access_token;
  if (!token) throw new Error("Not signed in.");
  const response = await fetch(path, { ...options, headers: { ...options.headers, Authorization: `Bearer ${token}` } });
  if (!response.ok) {
    const problem = await response.json().catch(() => ({}));
    throw new Error(problem.detail || "The server could not complete that request.");
  }
  return response.status === 204 ? null : response.json();
}

export const listConversations = () => authedFetch("/api/conversations");

export const deleteConversation = (id) => authedFetch(`/api/conversations/${id}`, { method: "DELETE" });

// Turn a stored row back into the message shape the chat screen already understands.
function toScreenMessage(row) {
  const meta = row.meta || {};
  return {
    role: row.role,
    text: row.content,
    sources: meta.sources || [],
    answerType: meta.answer_type,
    replyStyle: meta.reply_style,
    recordPoints: meta.record_points || [],
    suggestions: meta.suggestions || [],
    followUpQuestion: meta.follow_up_question || "",
    images: meta.images || [],
  };
}

export async function loadConversation(id) {
  const data = await authedFetch(`/api/conversations/${id}`);
  return data.messages.map(toScreenMessage);
}

export const renameConversation = (id, title) =>
  authedFetch(`/api/conversations/${id}`, {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ title }),
  });
