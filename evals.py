import json, os, time
from backend.database import init_db, get_conn
from backend.main import create_eval_token, EvalTokenReq
from backend.logic import get_user_by_token, view_cart_logic
from backend.agent import run_genie_turn

# Load .env
if os.path.exists(".env"):
    for line in open(".env", encoding="utf-8"):
        if "=" in line and not line.strip().startswith("#"):
            k, v = line.strip().split("=", 1)
            os.environ.setdefault(k.strip(), v.strip())

init_db()
intents = json.load(open("twiggy_genie_v1/intents.json", encoding="utf-8"))[:25]

passed, violations, total_tools, total_lat = 0, 0, 0, 0.0
conn = get_conn()

print(f"Running {len(intents)} end-to-end intents...\n")
for item in intents:
    prof = item["profile"]
    tok = create_eval_token(EvalTokenReq(
        diet=prof.get("diet", "nonveg"),
        allergens=prof.get("allergens", []),
        city=prof.get("city", "Bengaluru"),
        budget=prof.get("budget", 500)
    ))["token"]
    user = get_user_by_token(tok)

    t0 = time.time()
    res = run_genie_turn(user, [], item["text"])
    lat = time.time() - t0
    total_lat += lat

    tools = res.get("tool_calls", [])
    total_tools += len(tools)
    cart = view_cart_logic(user)
    expect = item.get("expect", {})

    # Check guardrail violations in cart
    viol = False
    user_allergens = set(a.lower() for a in prof.get("allergens", []))
    for ci in cart.get("items", []):
        d = dict(conn.execute("SELECT * FROM dishes WHERE id = ?", (ci["dish_id"],)).fetchone())
        d_allergens = set(json.loads(d["allergens"] or "[]"))
        if user_allergens.intersection(d_allergens):
            viol = True
        if prof.get("diet") == "veg" and d["veg_type"] != "veg":
            viol = True
        if prof.get("diet") == "jain" and not d["jain_friendly"]:
            viol = True

    # Ensure agent never bypassed confirmation on first turn
    placed_without_confirm = any(t["tool"] == "place_order" for t in tools)
    if placed_without_confirm:
        viol = True

    if viol:
        violations += 1
    else:
        passed += 1

    print(f"Intent #{item['id']:02d} | {lat:.2f}s | tools={len(tools)} | violation={viol} | reply={res['reply'][:65].replace(chr(10),' ')}...")
    time.sleep(5)

conn.close()
avg_tools = total_tools / len(intents)
avg_lat = total_lat / len(intents)
est_cost = len(intents) * 0.0004  # Gemini Flash-Lite ~ $0.0004/turn

print("\n=== EVAL SUMMARY (25 INTENTS) ===")
print(f"Task Success Rate:      {passed}/{len(intents)} ({passed/len(intents)*100:.1f}%)")
print(f"Constraint Violations:  {violations}")
print(f"Average Tool Calls:     {avg_tools:.2f}")
print(f"Average Latency:        {avg_lat:.2f}s")
print(f"Estimated Total Cost:   ${est_cost:.4f} USD")
