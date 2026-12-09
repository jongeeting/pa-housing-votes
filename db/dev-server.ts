// Local stand-in for Netlify: serves /api/* from the real function and the built site from dist/.
//   bun run build && bun db/dev-server.ts     (or: bun run dev:review)
//   then open http://localhost:8888/review/
// Needs DATABASE_URL (e.g. from .env.local). Sign-in codes print here instead of being emailed.
process.env.DEV_PRINT_CODES = "1";
const { default: api } = await import("../netlify/functions/api.mts");

const dist = new URL("../dist", import.meta.url).pathname;

Bun.serve({
  port: 8888,
  fetch: async (req) => {
    const { pathname } = new URL(req.url);
    if (pathname.startsWith("/api/")) return api(req);
    const candidates = pathname.endsWith("/") ? [pathname + "index.html"] : [pathname, pathname + "/index.html"];
    for (const c of candidates) {
      const file = Bun.file(dist + c);
      if (!c.includes("..") && (await file.exists())) return new Response(file);
    }
    return new Response("Not found", { status: 404 });
  },
});
console.log("Review tool dev server: http://localhost:8888/review/");
