# Day 0, part 1: the ideas, in plain words

Read this once now, then come back to it whenever a lesson uses a word you don't know. You don't need to memorise it.

## The big picture

An AI model has no memory between conversations. Everything it "knows" about you in a chat is text that someone put into its prompt. A memory layer is a program that decides what text to put there, and learns new text from your conversations.

So you are building three things: a **store** (where facts live), a **retriever** (which finds the right facts for a question), and **connectors** (which hand those facts to each AI tool).

## Programs talking to each other

| Word | Plain meaning | In this project |
| --- | --- | --- |
| Server | A program that runs all the time and waits for requests | `ctxd`, your memory service |
| Client | A program that sends requests to a server | Claude Code, Codex, your phone, the `ctx` command |
| HTTP | The language web programs use to talk. A request has a method (GET = read, POST = send), a path (`/api/search`) and sometimes a body | Every client talks to `ctxd` over HTTP |
| JSON | A text format for data: `{"name": "Nishkarsh", "gpu": "RTX 4050"}` | Requests and replies are JSON |
| API | The list of paths a server accepts and what each one does | `/api/events`, `/api/search` and so on |
| Port | A numbered door on a computer. One program listens on each | `ctxd` on 8765, Qdrant on 6333, Ollama on 11434 |
| localhost | "This same computer". `http://localhost:8765` means "`ctxd` on my laptop" | Used everywhere until week 4 |
| curl | A terminal command that sends an HTTP request, so you can test a server by hand | Your main testing tool |

## Storing things

| Word | Plain meaning | In this project |
| --- | --- | --- |
| Database | Organised storage you can query. Data sits in **tables** of **rows** and **columns**, like a spreadsheet | SQLite holds events and memories |
| SQLite | A database that is just one file. No server to run | `~/ctx-data/ctx.db` |
| SQL | The language for asking a database things: `SELECT text FROM memories WHERE scope = 'me'` | You will write simple SQL from day 2 |
| Migration | A numbered change to the database's structure, applied once, in order | How new tables get added safely |
| Append-only log | A table you only ever add to, never edit or delete | The raw `events` table |

## Finding things

| Word | Plain meaning | In this project |
| --- | --- | --- |
| Keyword search | Finds text that contains the same words. Good for names like "Qdrant" or "RTX 4050" | SQLite FTS5 |
| Embedding | A list of numbers (here 768 of them) that represents what a sentence means. Sentences that mean similar things get similar lists | Made by `nomic-embed-text` in Ollama |
| Vector | Another word for that list of numbers | |
| Vector database | A database that finds the vectors closest to a query vector, so it finds text with similar meaning even with different words | Qdrant |
| Cosine similarity | The score for how close two vectors are. 1.0 is identical meaning, near 0 is unrelated | Used to spot duplicates |
| Hybrid search | Run keyword and vector search together and merge the results | Your retriever |
| Top-k | "The best k results", for example the top 8 | |

## The AI side

| Word | Plain meaning | In this project |
| --- | --- | --- |
| LLM | Large language model: the AI that reads text and writes text | Claude, GPT, Qwen and others |
| Ollama | A program that runs LLMs on your own laptop and serves them over HTTP | Runs your local models |
| Prompt and context window | Everything the model reads before it answers. It has a size limit, counted in tokens | Memory is added here |
| Token | A piece of a word. Roughly 4 English characters per token | Used to budget how much memory to add |
| System message | Instructions placed before the conversation that the model treats as background | Where injected memory goes |
| Extraction | Asking an LLM to read a conversation and pull out facts worth keeping | Turns chats into memories |
| MCP | Model Context Protocol: a standard way for AI apps to call tools on a server. Write your tools once and Claude, Codex and Cursor can all use them | Your `context`, `search` and `remember` tools |
| Proxy | A program that sits between a client and a server and can change messages on the way | Adds memory to local model calls |
| Hook | A script an app runs automatically at a moment, such as "user sent a prompt" | Claude Code hooks fetch memory |

## Keeping it safe

| Word | Plain meaning | In this project |
| --- | --- | --- |
| Tier | A label saying who may see a memory: `public`, `private` or `local_only` | Checked on every read |
| API key or token | A long random password a client sends to prove who it is | One per client |
| Hash | A one-way scramble of text. You store the hash of a key, never the key itself | Protects keys if the database leaks |
| Encryption | Scrambling data so only someone with the key can read it | Backups of private data |
| Tailscale | A private network between your own devices, anywhere in the world | Phone and Redmi 8 reach the Omen |

## Tools you'll use daily

| Word | Plain meaning |
| --- | --- |
| Terminal | The window where you type commands |
| git | Saves snapshots (commits) of your code so you can go back. GitHub stores them online |
| Python virtual environment | A private folder of libraries for one project, so projects don't clash |
| uv | A fast tool that creates the environment, installs libraries and runs your code |
| FastAPI | A Python library for writing HTTP servers with very little code |
| Docker | Runs a program in a sealed box with everything it needs. You'll use it for Qdrant |
| systemd | Ubuntu's manager for programs that should start automatically and stay running |
