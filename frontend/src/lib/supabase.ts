import { createClient } from "@supabase/supabase-js";

// Supabase is used for AUTH only. All business data goes through the Django API.
export const supabase = createClient(
  import.meta.env.VITE_SUPABASE_URL,
  import.meta.env.VITE_SUPABASE_PUBLISHABLE_KEY,
);
