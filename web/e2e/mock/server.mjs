// Starts the mocked provider of handler.mjs on this computer.
//
//   node e2e/mock/server.mjs [port]          (default 4010)
//
// Then build and start the site against it:
//   API_ORIGIN=http://127.0.0.1:4010 NEXT_PUBLIC_SUPABASE_URL=http://127.0.0.1:4010 \
//   NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY=mock  next build && next start
import { createServer } from "node:http";

import { handler } from "./handler.mjs";

const PORT = Number(process.argv[2] ?? 4010);

const server = createServer(handler);
// The proxy of Next.js keeps its connections. A closed one would look like a broken backend.
server.keepAliveTimeout = 600_000;
server.listen(PORT, "127.0.0.1", () => console.log(`Mocked provider on http://127.0.0.1:${PORT}`));
