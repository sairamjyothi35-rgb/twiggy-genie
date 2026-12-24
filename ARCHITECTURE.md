# Twiggy Genie Architecture

## System Overview
- **Genie Web App (`frontend/index.html`)**: Single-page interface for login, streaming chat, collapsible MCP tool-call traces, live cart panel, and order tracking.
- **FastAPI Gateway (`backend/main.py`)**: Serves the web UI, REST Commerce API (`/api/*`), automated eval token endpoint (`POST /api/eval/token`), and mounts the Streamable HTTP MCP server at `/mcp`.
- **MCP Server (`backend/mcp_server.py`)**: Uses MCP Python SDK v2 (`MCPServer`) with per-user Bearer token context isolation and exposes 8 typed tools (`search_restaurants`, `get_menu`, `add_to_cart`, `view_cart`, `preview_order`, `place_order`, `track_order`, `cancel_order`).
- **Genie AI Agent (`backend/agent.py`)**: Powered by Gemini 3.5 Flash-Lite with Automatic Function Calling (AFC), multi-turn cart editing, single clarifying questions on ambiguous prompts, and XML-fenced catalog data.
- **Core Logic & Guardrails (`backend/logic.py` + `backend/database.py`)**: SQLite database seeded with exact dataset IDs (`R001`–`R120`, `D0001`–`D3000`). Enforces deterministic diet/allergen checks, closed-restaurant blocking, single-use 5-minute expiring `confirmation_id` tokens, `> ₹2,000` acknowledgment gates, prompt-injection sanitization, Haversine distance ETA, and simulated order progression (`PLACED` → `ACCEPTED` → `PREPARING` → `OUT_FOR_DELIVERY` → `DELIVERED`).

## Data Model (SQLite)
- `users`: `id`, `email`, `password_hash`, `name`, `city`, `address`, `lat`, `lng`, `diet`, `allergens`, `budget`, `token`
- `restaurants`: `id`, `name`, `city`, `cuisine`, `description`, `lat`, `lng`, `rating`, `open_hours`, `is_open`, `price_band`
- `dishes`: `id`, `restaurant_id`, `name`, `veg_type`, `jain_friendly`, `spice_level`, `allergens`, `price`, `prep_minutes`, `rating`
- `cart_items`: `id`, `user_id`, `dish_id`, `quantity`
- `order_previews`: `confirmation_id`, `user_id`, `cart_snapshot`, `total_amount`, `requires_high_value_ack`, `expires_at`, `used`
- `orders`: `id`, `user_id`, `restaurant_id`, `restaurant_name`, `items`, `total_amount`, `status`, `eta_minutes`, `created_at`

## Key Design Trade-offs (Walkthrough Summary)
1. **Why `confirmation_id` lives in backend code**: LLMs are probabilistic and vulnerable to prompt injection. Storing an expiring, single-use `confirmation_id` in SQLite guarantees `place_order` can never run without an explicit `preview_order` step for that user.
2. **Code-level guardrails vs. prompt-only rules**: Diet, allergen, closed-restaurant, and `> ₹2,000` rules are enforced in `backend/logic.py` so both external MCP clients and the Genie web app obey identical safety constraints.
3. **Ask vs. Act boundary**: Genie asks one short clarifying question when a request has no actionable constraints (e.g., `"order lunch"`), and acts immediately with tool calls when specific preferences (cuisine, spice, price, ETA, or dish) are given.
4. **Eval failure & fix**: Initial eval runs hit free-tier `429`/`503` rate spikes and hid AFC tool traces; adding retry backoff and parsing `automatic_function_calling_history` achieved 25/25 (100%) task success with 0 constraint violations.
