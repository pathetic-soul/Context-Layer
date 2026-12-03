# Day 25: connect the Claude app

Week 4 · planned Wed 9 Dec

**Why today matters.** This is the version you'll use most on your phone: the Claude app, on mobile, knowing your stack and preferences from your own server.

## Learn first

- **A custom connector** is how the Claude app talks to an MCP server you run. You add it once on the web, and it is available in the desktop and mobile apps too.
- **The app decides when to call tools.** Unlike your proxy, you can't inject memory into its prompt. You can only make calling `context` very likely, through your profile instructions and good tool descriptions.
- **Two memories can coexist.** The Claude app has its own memory features. Yours is the one shared with every other tool. Some overlap is fine.
- **Availability and menu names change.** Look up "custom connectors" in Claude's help center for the current steps and which plans include them before you start.

## Do it

1. On claude.ai in a browser, open the connector settings and add a custom connector. Name it `ctx`. Paste the full public URL from day 24, including the secret path. Choose no authentication if asked.

2. Open a new chat, enable the `ctx` connector in the chat's tools menu, and ask: "Use ctx to tell me what you know about my coding preferences." Approve the tool call.

3. Make it habitual. In your Claude profile's personal preferences, add:

```
I run a memory server called ctx. At the start of a conversation about my work,
projects or preferences, call ctx's context tool with my request before answering.
When I state a lasting preference or decision, offer to save it with ctx remember.
```

4. Test from your phone, on mobile data: start a chat about something only your memory knows, such as "How should I structure a new FastAPI service, given my usual stack?".

5. Look at what was retrieved:

```sql
SELECT ts, query, tokens FROM retrievals WHERE client = 'cloud-public' ORDER BY id DESC LIMIT 5;
```

Then run the leak check from day 24.

## Check it worked

- On your phone, Claude's answer uses facts from your public memories, and you can see the `ctx` tool call.
- A "remember" from the app appears on your Review page as pending.
- The leak check still prints 0.

## If it breaks

- **The connector won't add.** The URL must be reachable from the internet. The public app has no `/health` route, so test with the Inspector from outside your tailnet, or check `journalctl --user -u ctx-public` for incoming requests.
- **Claude never calls the tool on its own.** That's expected sometimes. Say "check ctx" at the start, and tighten the profile text.

## Commit and log

Add `docs/clients/claude-app.md` with the steps and the profile text, and commit. Log question: how often, out of five chats, did Claude call `context` without being asked?
