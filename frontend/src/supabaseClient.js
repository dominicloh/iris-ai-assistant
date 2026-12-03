// One shared Supabase client for the whole frontend.
// The URL and publishable key are designed to be public: they identify your project,
// they do not grant extra power. The SECRET key must never appear anywhere in frontend code.
import { createClient } from "@supabase/supabase-js";

const url = import.meta.env.VITE_SUPABASE_URL;
const key = import.meta.env.VITE_SUPABASE_PUBLISHABLE_KEY;

// null (instead of crashing) lets the UI show a clear "not configured" message.
export const supabase = url && key ? createClient(url, key) : null;
