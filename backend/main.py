import contextlib, json, os, uuid
from fastapi import FastAPI, Header, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from pydantic import BaseModel
from backend.database import init_db, get_conn, CITY_COORDS
from backend.logic import (
    get_user_by_token, search_restaurants_logic, get_menu_logic,
    add_to_cart_logic, view_cart_logic, preview_order_logic,
    place_order_logic, track_order_logic, cancel_order_logic
)
from backend.mcp_server import mcp, current_user_var
from backend.agent import run_genie_turn

# Load .env file if present
env_path = os.path.join(os.path.dirname(__file__), "..", ".env")
if os.path.exists(env_path):
    for line in open(env_path, encoding="utf-8"):
        if "=" in line and not line.strip().startswith("#"):
            k, v = line.strip().split("=", 1)
            os.environ.setdefault(k.strip(), v.strip())

init_db()
mcp_asgi = mcp.streamable_http_app(stateless_http=True)

@contextlib.asynccontextmanager
async def lifespan(app: FastAPI):
    async with mcp.session_manager.run():
        yield

app = FastAPI(title="Twiggy Genie API & MCP Server", lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_credentials=True, allow_methods=["*"], allow_headers=["*"])

def auth_user(authorization: str | None) -> dict:
    user = get_user_by_token(authorization or "")
    if not user:
        raise HTTPException(status_code=401, detail="Invalid or missing Bearer token")
    return user

class EvalTokenReq(BaseModel):
    diet: str = "nonveg"
    allergens: list[str] = []
    city: str = "Bengaluru"
    budget: float = 500.0

class AuthReq(BaseModel):
    email: str
    password: str
    name: str = "User"
    city: str = "Bengaluru"
    address: str = "City Center"
    diet: str = "nonveg"
    allergens: list[str] = []
    budget: float = 500.0

class ChatReq(BaseModel):
    message: str
    history: list[dict] = []

@app.post("/api/eval/token")
def create_eval_token(req: EvalTokenReq):
    uid = "eval_" + uuid.uuid4().hex[:10]
    tok = "tok_" + uuid.uuid4().hex
    lat, lng = CITY_COORDS.get(req.city.lower(), (12.9716, 77.5946))
    conn = get_conn()
    conn.execute(
        "INSERT INTO users (id, email, password_hash, name, city, address, lat, lng, diet, allergens, budget, token) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (uid, f"{uid}@eval.twiggy", "eval", f"Eval {req.city}", req.city, f"{req.city} Center", lat, lng, req.diet.lower(), json.dumps([a.lower() for a in req.allergens]), req.budget, tok)
    )
    conn.commit()
    conn.close()
    return {"token": tok}

@app.post("/api/signup")
def signup(req: AuthReq):
    uid = "user_" + uuid.uuid4().hex[:8]
    tok = "tok_" + uuid.uuid4().hex
    lat, lng = CITY_COORDS.get(req.city.lower(), (12.9716, 77.5946))
    conn = get_conn()
    try:
        conn.execute(
            "INSERT INTO users (id, email, password_hash, name, city, address, lat, lng, diet, allergens, budget, token) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (uid, req.email, req.password, req.name, req.city, req.address, lat, lng, req.diet.lower(), json.dumps([a.lower() for a in req.allergens]), req.budget, tok)
        )
        conn.commit()
    except Exception:
        conn.close()
        raise HTTPException(status_code=400, detail="Email already registered")
    conn.close()
    return {"token": tok, "name": req.name, "city": req.city, "diet": req.diet, "allergens": req.allergens, "budget": req.budget}

@app.post("/api/login")
def login(req: AuthReq):
    conn = get_conn()
    row = conn.execute("SELECT * FROM users WHERE email = ? AND password_hash = ?", (req.email, req.password)).fetchone()
    conn.close()
    if not row:
        raise HTTPException(status_code=401, detail="Invalid credentials")
    u = dict(row)
    return {"token": u["token"], "name": u["name"], "city": u["city"], "diet": u["diet"], "allergens": json.loads(u["allergens"]), "budget": u["budget"]}

@app.get("/api/me")
def get_me(authorization: str | None = Header(default=None)):
    u = auth_user(authorization)
    return {"id": u["id"], "name": u["name"], "city": u["city"], "diet": u["diet"], "allergens": json.loads(u["allergens"]), "budget": u["budget"], "cart": view_cart_logic(u), "latest_order": track_order_logic(u)}

@app.get("/api/restaurants")
def api_restaurants(city: str | None = None, cuisine: str | None = None, max_price: float | None = None, min_rating: float | None = None, max_eta: int | None = None, query: str | None = None, authorization: str | None = Header(default=None)):
    u = auth_user(authorization)
    return search_restaurants_logic(u, city, cuisine, max_price, min_rating, max_eta, query)

@app.get("/api/restaurants/{restaurant_id}/menu")
def api_menu(restaurant_id: str, authorization: str | None = Header(default=None)):
    u = auth_user(authorization)
    return get_menu_logic(u, restaurant_id)

@app.get("/api/cart")
def api_cart(authorization: str | None = Header(default=None)):
    u = auth_user(authorization)
    return view_cart_logic(u)

@app.post("/api/cart/add")
def api_cart_add(dish_id: str, quantity: int = 1, authorization: str | None = Header(default=None)):
    u = auth_user(authorization)
    return add_to_cart_logic(u, dish_id, quantity)

@app.post("/api/orders/preview")
def api_preview(authorization: str | None = Header(default=None)):
    u = auth_user(authorization)
    return preview_order_logic(u)

@app.post("/api/orders/place")
def api_place(confirmation_id: str, high_value_acknowledged: bool = False, authorization: str | None = Header(default=None)):
    u = auth_user(authorization)
    return place_order_logic(u, confirmation_id, high_value_acknowledged)

@app.get("/api/orders/track")
def api_track(order_id: str | None = None, authorization: str | None = Header(default=None)):
    u = auth_user(authorization)
    return track_order_logic(u, order_id)

@app.post("/api/chat")
def api_chat(req: ChatReq, authorization: str | None = Header(default=None)):
    u = auth_user(authorization)
    return run_genie_turn(u, req.history, req.message)

# Serve Frontend HTML
@app.get("/")
def serve_ui():
    html_path = os.path.join(os.path.dirname(__file__), "..", "frontend", "index.html")
    if os.path.exists(html_path):
        return FileResponse(html_path)
    return {"status": "Twiggy Genie Backend Running"}

# Streamable HTTP MCP endpoint at /mcp with Bearer token auth
@app.api_route("/mcp", methods=["GET", "POST", "DELETE"])
async def mcp_endpoint(request: Request):
    user = get_user_by_token(request.headers.get("authorization", ""))
    if not user:
        raise HTTPException(status_code=401, detail="Unauthorized MCP request: missing or invalid Bearer token")
    token = current_user_var.set(user)
    try:
        # Rewrite path to /mcp for MCPServer streamable_http_app
        scope = dict(request.scope)
        scope["path"] = "/mcp"
        await mcp_asgi(scope, request.receive, request._send)
    finally:
        current_user_var.reset(token)
