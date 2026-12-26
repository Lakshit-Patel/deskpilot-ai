# DeskPilot AI workspace

React, TypeScript and Vite client for the local synthetic HR and IT helpdesk.
Use Node 24 and the repository's locked frontend dependencies. From this directory:

```bash
npm ci
npm run build
npm run lint
node --test tests/*.test.mjs
npm run dev -- --host 127.0.0.1
```

Start FastAPI on loopback port 8000 following [the setup guide](../docs/phase5a.md).
Vite proxies /api to FastAPI. Keep credentials in the server environment.
Sign-out discards chat history, draft text and pending media. Review dictated
text before sending. Listening requires external Microsoft speech processing.

See [voice setup](../docs/phase5b.md) and [security review](../docs/phase5c.md).
