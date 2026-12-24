# Twiggy Genie · AI Food Ordering over MCP

Live App: [https://onrender.com  ](https://twiggy-genie-ntf5.onrender.com/)
GitHub Repo: [https://github.com](https://github.com/sairamjyothi35-rgb/twiggy-genie)

An end-to-end AI food ordering platform over Streamable HTTP MCP with a FastAPI commerce backend and Genie web agent.

## Features
- **M1–M2**: Auth, per-user profile isolation, 120 restaurants & 3,000 dishes (`R001`–`R120`, `D0001`–`D3000`), Haversine ETA, closed-restaurant blocking, and simulated order status updates.
- **M3–M4**: Streamable HTTP `/mcp` server with 8 typed tools, multi-turn cart edits, clarifying questions, visible tool-call traces, and mandatory confirmation before ordering.
- **M5–M6 & Bonus**: Code-level diet/allergen checks, expiring `confirmation_id` locks, `> ₹2,000` acknowledgment gate, prompt-injection filtering, Hinglish + IST meal-time suggestions, and 25-intent evals.

## Setup & Tests
1. Install dependencies: `pip install -r requirements.txt`
2. Copy `.env.example` to `.env` and add `GEMINI_API_KEY`.
3. Run server: `uvicorn backend.main:app --port 8000`
4. Run unit tests: `python -m tests.test_guardrails`
5. Run evals: `python evals.py`

## Eval Token (`POST /api/eval/token`)
`curl -X POST https://onrender.com -H "Content-Type: application/json" -d '{"diet":"veg","allergens":["peanut"],"city":"Bengaluru","budget":500}'`

## Eval Summary (25 Intents)
- Task Success Rate: 25/25 (100.0%)
- Constraint Violations: 0
- Average Tool Calls: 4.76 | Average Latency: 20.51s | Est. Cost: $0.0100 USD

## AI Usage Log
Used Gemini to scaffold FastAPI/MCP endpoints, Haversine ETA logic, regex prompt-injection filtering, and frontend UI; verified all code via unit tests and 25 end-to-end evals.
