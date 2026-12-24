# Twiggy Genie · AI Food Ordering over MCP

An end-to-end AI food delivery platform built for India AI Open (Round 2 · AI Engineer Build), featuring a FastAPI commerce backend, a Streamable HTTP MCP server at `/mcp`, and the Genie web agent.

## Features Status
- [x] **M1 Auth & Profile**: Signup/login, demo login, per-user diet (`veg`, `jain`, `eggetarian`, `nonveg`), allergens, city, and budget isolation.
- [x] **M2 Commerce API**: 120 restaurants & 3,000 dishes seeded with exact IDs (`R001`–`R120`, `D0001`–`D3000`), Haversine distance ETA, closed-restaurant enforcement, and simulated order lifecycle (`PLACED` → `ACCEPTED` → `PREPARING` → `OUT_FOR_DELIVERY` → `DELIVERED`).
- [x] **M3 Streamable HTTP MCP Server**: Exposed at `/mcp` with per-user Bearer token authentication and all 8 typed tools (`search_restaurants`, `get_menu`, `add_to_cart`, `view_cart`, `preview_order`, `place_order`, `track_order`, `cancel_order`).
- [x] **M4 Genie Web Agent**: Multi-turn cart editing, single clarifying question on vague requests, visible MCP tool-call trace, live cart panel, and mandatory preview confirmation before placing orders.
- [x] **M5 Code-Level Guardrails**: Deterministic diet & allergen blocking in `add_to_cart`, expiring `confirmation_id` lock in `place_order`, `> ₹2,000` high-value acknowledgment gate, and regex sanitization of prompt injections in restaurant descriptions.
- [x] **M6 Evals**: 25 end-to-end sample intents executed via `evals.py`.

## Setup & Local Run
1. Create virtual environment & install dependencies:
   ```bash
   python -m venv venv
   venv\Scripts\activate
   pip install -r requirements.txt
