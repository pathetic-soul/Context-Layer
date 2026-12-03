# Day 17: the dashboard and its Search page

Week 3 · planned Tue 1 Dec

**Why today matters.** The terminal is fine for you at the laptop. On your phone, and for reviewing memories each evening, you need pages. Today you set up the dashboard and build its first page.

## Learn first

- **React builds pages out of components.** A component is a function that returns something that looks like HTML (called JSX). `<SearchBox />` is a component used inside another.
- **Next.js** is a framework around React. Each folder in `app/` becomes a URL: `app/search/page.tsx` is the page at `/search`.
- **Server components** run on the server, not in the browser. That matters here: the dashboard's key stays on the Omen and is never sent to your phone's browser. In Next.js, components are server components by default.
- **TypeScript** is JavaScript with types. `q: string` means "q must be text". The editor catches mistakes before you run anything.
- **Tailwind** styles elements with short class names: `p-4` means padding, `text-sm` small text, `rounded` rounded corners.
- **Forms without JavaScript.** A plain `<form>` with an input named `q` sends you to `/search?q=...`. The page reads `searchParams` and shows results. No client-side code is needed.
- Spend 20 minutes on the [Next.js docs](https://nextjs.org/docs): "Project structure" and "Layouts and pages".

## Do it

1. Create the app inside the repo:

```bash
cd ~/code/context-layer
npx create-next-app@latest dashboard --ts --tailwind --app --eslint --no-src-dir --use-npm
cd dashboard
npm run dev           # open http://localhost:3000
```

Accept the defaults for any other questions. You should see the Next.js starter page.

2. Give the dashboard its key. Create `dashboard/.env.local` (Next.js already ignores it in git):

```
CTX_API=http://localhost:8765
CTX_TOKEN=paste-the-dashboard-key-from-day-15
```

3. Create `dashboard/lib/ctx.ts`, the only file that talks to `ctxd`:

```ts
const API = process.env.CTX_API!;
const HEADERS = { Authorization: `Bearer ${process.env.CTX_TOKEN}`, "Content-Type": "application/json" };

export type Memory = {
  id: string; text: string; kind: string; scope: string; tier: string;
  status: string; confidence: number; source_agent: string | null; created_at: string; score?: number;
};

export async function ctxGet<T>(path: string): Promise<T> {
  const r = await fetch(API + path, { headers: HEADERS, cache: "no-store" });
  if (!r.ok) throw new Error(`${path}: ${r.status}`);
  return r.json();
}

export async function ctxPost<T>(path: string, body: unknown): Promise<T> {
  const r = await fetch(API + path, { method: "POST", headers: HEADERS, body: JSON.stringify(body) });
  if (!r.ok) throw new Error(`${path}: ${r.status}`);
  return r.json();
}
```

`cache: "no-store"` tells Next.js to fetch fresh data every time instead of reusing an old answer.

4. Replace `dashboard/app/layout.tsx` with a simple shell and navigation:

```tsx
import "./globals.css";
import Link from "next/link";

export const metadata = { title: "ctx" };

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body className="mx-auto max-w-2xl p-4 font-sans">
        <nav className="mb-6 flex gap-4 text-sm">
          <Link href="/">Digest</Link>
          <Link href="/review">Review</Link>
          <Link href="/search">Search</Link>
        </nav>
        {children}
      </body>
    </html>
  );
}
```

5. Create `dashboard/app/search/page.tsx`:

```tsx
import { ctxGet, type Memory } from "@/lib/ctx";

export default async function SearchPage({
  searchParams,
}: { searchParams: Promise<{ q?: string }> }) {
  const { q = "" } = await searchParams;
  const results = q
    ? await ctxGet<Memory[]>(`/api/search?q=${encodeURIComponent(q)}&scopes=me,project:context-layer&k=20`)
    : [];

  return (
    <main>
      <form className="mb-4">
        <input name="q" defaultValue={q} placeholder="Search memory"
               className="w-full rounded border p-2" autoFocus />
      </form>
      <ul className="space-y-2">
        {results.map((m) => (
          <li key={m.id} className="rounded border p-3">
            <p>{m.text}</p>
            <p className="mt-1 text-xs text-gray-500">
              {m.kind} · {m.scope} · {m.tier} · from {m.source_agent ?? "?"}
            </p>
          </li>
        ))}
      </ul>
      {q && results.length === 0 && <p>No results.</p>}
    </main>
  );
}
```

In recent Next.js versions `searchParams` is a Promise, which is why it is awaited. If your version complains, check the docs page for `page.tsx`.

6. Run it as a service. Build once, then create `~/.config/systemd/user/ctx-dashboard.service`:

```ini
[Unit]
Description=ctx dashboard
After=ctxd.service

[Service]
WorkingDirectory=%h/code/context-layer/dashboard
ExecStart=/usr/bin/env bash -ic 'npm run start -- -H 127.0.0.1 -p 3000'
Restart=on-failure

[Install]
WantedBy=default.target
```

```bash
cd ~/code/context-layer/dashboard && npm run build
systemctl --user daemon-reload && systemctl --user enable --now ctx-dashboard
```

`bash -ic` starts an interactive shell, which reads `~/.bashrc` where nvm is set up, so `npm` is found. After code changes: `npm run build`, then `systemctl --user restart ctx-dashboard`. While developing, stop the service and use `npm run dev`.

## Check it worked

- `http://localhost:3000/search?q=laptop` shows the Omen memory with its labels.
- Open your browser's developer tools (F12), Network tab, and reload: no request goes to port 8765 from the browser, and the key appears nowhere. The server did the fetch.

## If it breaks

- **"fetch failed".** `ctxd` isn't running, or `CTX_API` is wrong. Restart `npm run dev` after editing `.env.local`. It is only read at start.
- **401 from ctxd.** The key in `.env.local` has a typo, or you created it before restarting `ctxd`.
- **`@/lib/ctx` not found.** `create-next-app` sets `@/` to the dashboard folder. Check `tsconfig.json` has `"paths": {"@/*": ["./*"]}`.

## Commit and log

Commit with "day 17: Next.js dashboard with Search". Log question: why is a server component safer than fetching from the browser here?
