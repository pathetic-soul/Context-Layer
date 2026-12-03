# How to use this guide

This guide turns the 30-day plan into lessons you can follow with no prior experience. Do Day 0 first (`00a-concepts.md`, then `00b-setup.md`), then one day at a time.

Each day is one lesson with the same six parts, so you always know what comes next:

1. **Why today matters.** What the piece does in the finished system.
2. **Learn first.** The ideas you need, in plain words. Read this before touching the keyboard.
3. **Do it.** Numbered steps with every command and every file.
4. **Check it worked.** What you should see. If you see it, the day is done.
5. **If it breaks.** The errors beginners hit most often on that step.
6. **Commit and log.** Save your work to git and write three lines in your learning log.

## The daily routine (about 90 minutes)

| Minutes | What you do |
| --- | --- |
| 0 to 15 | Read "Why" and "Learn first". Look up any word you don't know |
| 15 to 75 | Type the code yourself. Do not copy and paste whole files |
| 75 to 85 | Run the checks |
| 85 to 90 | Commit, then write your log entry |

Typing instead of pasting is slower, but it is how you learn. When you type a line, you notice it. When you paste a file, you don't. Paste only long config blocks such as JSON settings.

## Your learning log

Keep a file called `LEARNING.md` in the repo. After each day, write three lines:

- **Built:** what now works that didn't yesterday.
- **Learned:** one idea you understand now.
- **Confused by:** one thing you still don't get. Ask about it the next day.

By day 30 this file is the best material for your launch posts.

## When you get stuck

1. **Read the whole error.** The last line says what went wrong. The lines above say where.
2. **Paste the error into Claude or Codex with the file.** Ask "explain why this happens" before asking for the fix. You are learning, not just shipping.
3. **Set a 30-minute limit.** If it is still broken, write it under "Confused by", do the 25-minute version of the day, and move on. Saturday is the buffer.

## Using an agent as your tutor

Give the agent `AGENTS.md` and today's lesson file, nothing more. Ask it to explain before it writes code, and to stay inside today's lesson.

## Dates

The plan starts Day 1 on Sunday 15 November. If you start on Monday 16 November instead, move everything by one day. Release lands on 15 December. The lessons don't depend on the dates.

The code is written for Python 3.12 on Ubuntu 24.04, with library versions current in late 2026. If a library has changed its interface since, the error will usually name the function. Check that library's docs, linked in the lesson.
