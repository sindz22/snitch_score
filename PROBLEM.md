# Krikbuzz Live: a live cricket match centre with AI

Full Stack Developer · Build (India AI Open, Round 2). Deadline: Sun 27 Dec 2026, 11:59 PM IST.

## Overview

India watches cricket on its phone. When a match is on, millions of fans open the same screen at the same second: the score must update in under a second for everyone, a fan who loses network must catch up without missing a ball, and the app should feel alive with commentary, predictions and chat. Build Krikbuzz Live: a real-time match centre that any fan would keep open through a match.

## Architecture expected

- Web client (mobile-first) with a live scoreboard, ball-by-ball feed, predictions, leaderboard, fan chat and "Ask the match".
- API (auth, matches, predictions, chat, ask) and a WebSocket hub that fans out every ball to every connected fan.
- A ball simulator (you build it) that drives an always-live demo match with id `demo`, at least one ball every 3 seconds, looping forever.
- Persistent storage for users, balls, predictions and chat.
- An LLM for commentary, Q&A and moderation (Gemini, Groq, OpenRouter, Bedrock...).

## Tech stack

Any. Suggested: Next.js or React, Node (Express or NestJS) or Python (FastAPI) or Java (Spring Boot), Postgres or MongoDB, ws / Socket.IO / native WebSockets, Redis for pub/sub if you scale out.

## Required contract (the tests use it)

- `GET /api/health` → `{ "status": "ok" }`
- `POST /api/auth/signup {email,password,name}` and `POST /api/auth/login {email,password}` → `{ "token": "...", "user": {...} }`. Bearer token auth.
- `GET /api/matches`
- `GET /api/matches/:id/balls?since=<seq>` → `{ "balls": [...] }` every ball after seq.
- WebSocket at `/ws?matchId=<id>&since=<seq>`; every ball is a JSON message with `"type": "ball"` and an increasing integer `"seq"`.
- `POST /api/matches/:id/predictions {innings, over, bucket}` with bucket `0-5`, `6-10` or `11+`.
- `GET /api/matches/:id/leaderboard`
- `POST /api/matches/:id/chat {text}`
- `POST /api/matches/:id/ask {question}` → `{ "answer": "..." }`
- `POST /api/matches/:id/simulate` is admin only.

## Mandatory requirements

- **M1 Auth and roles:** sign up and log in; roles fan and admin enforced on the server.
- **M2 Live feed:** every delivery stored with a sequence number; scoreboard with runs, wickets, overs (legal balls only) and run rate, correct to the ball.
- **M3 Realtime:** WebSocket fan-out to every fan of a match within 1 second; a reconnecting client sends its last seq and gets every missed ball, in order, before live ones.
- **M4 Predictions:** before each over, fans predict the runs bucket for the next over. Locked when the over starts, one prediction per fan per over, scored after the over (10 for the right bucket, 3 for the next one), live leaderboard.
- **M5 Fan chat:** realtime chat per match, a rate limit (5 messages per 10 seconds), and AI moderation that blocks abuse (HTTP 422).
- **M6 AI:** (a) one line of AI commentary for every ball, generated from the ball data only and never blocking the live feed; (b) "Ask the match" answers questions like "who is the top scorer?" from your stored data, never inventing a number, and refusing what the data can't answer.
- **M7 Product quality:** responsive mobile UI, loading, empty and error states, keyboard and screen-reader basics.

## Good to have

- **G1:** Scale the WebSocket hub across 2 instances with Redis pub/sub.
- **G2:** An AI innings summary with 3 highlights when an innings ends.

## Bonus

Push notifications for wickets. A PWA that works offline for the scorecard. Voice "Ask the match".

## Evaluation checklist

| Area | What they look for | Points |
|---|---|---|
| Auth and roles | Secure auth, roles on the server | 10 |
| Live feed and data model | Sequenced balls, replay, correct scorecard | 12 |
| Realtime | 50 clients on the live link, every ball to every client within 1 s; reconnect replay | 20 |
| Predictions and leaderboard | Locking, scoring, no double predictions | 15 |
| Fan chat | Realtime, rate limit, AI moderation | 10 |
| AI features | Grounded commentary and answers, guardrails | 18 |
| Engineering | Contract tests, unit tests, docs, commits, UX | 15 |
| Bonus | Any bonus feature, working live | +30 |

100 core points plus up to 30 bonus, capped at 100.

## Walkthrough questions

- How does a reconnecting fan get missed balls?
- How do you stop the AI from inventing stats?
- What breaks first at 100,000 fans?

## Submission checklist

- Public repo, created after 21 Dec, with commits across the 5 days
- No secrets in the repo or its history
- Live link works in an incognito window and stays up until 31 Jan
- `README.md`: setup, `.env.example`, test logins, feature status, AI usage log
- `ARCHITECTURE.md`: diagram, data model, trade-offs
- Required endpoints and tool names kept exactly
