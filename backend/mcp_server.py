import contextvars
from mcp.server.mcpserver import MCPServer
from backend.logic import (
    get_user_by_token,
    search_restaurants_logic,
    get_menu_logic,
    add_to_cart_logic,
    view_cart_logic,
    preview_order_logic,
    place_order_logic,
    track_order_logic,
    cancel_order_logic,
)

# Holds the authenticated user for the current HTTP/MCP request
current_user_var: contextvars.ContextVar[dict | None] = contextvars.ContextVar("current_user", default=None)

mcp = MCPServer("Twiggy Genie MCP")

def _require_user() -> dict:
    user = current_user_var.get()
    if not user:
        raise ValueError("Unauthorized: Missing or invalid Bearer token.")
    return user

@mcp.tool()
def search_restaurants(
    city: str | None = None,
    cuisine: str | None = None,
    max_price: float | None = None,
    min_rating: float | None = None,
    max_eta: int | None = None,
    query: str | None = None,
) -> list[dict]:
    """Search restaurants matching city, cuisine, price, rating, and delivery ETA."""
    user = _require_user()
    return search_restaurants_logic(user, city, cuisine, max_price, min_rating, max_eta, query)

@mcp.tool()
def get_menu(
    restaurant_id: str,
    max_price: float | None = None,
    max_spice: int | None = None,
    min_spice: int | None = None,
) -> dict:
    """Get a restaurant's menu automatically filtered for the user's diet and allergens."""
    user = _require_user()
    return get_menu_logic(user, restaurant_id, max_price, max_spice, min_spice)

@mcp.tool()
def add_to_cart(dish_id: str, quantity: int = 1) -> dict:
    """Add a dish to the user's cart (or update quantity). Enforces diet, allergen, and open-restaurant rules."""
    user = _require_user()
    return add_to_cart_logic(user, dish_id, quantity)

@mcp.tool()
def view_cart() -> dict:
    """View all items, total price, and estimated delivery time in the user's current cart."""
    user = _require_user()
    return view_cart_logic(user)

@mcp.tool()
def preview_order() -> dict:
    """Generate an order preview and an expiring confirmation_id required before placing an order."""
    user = _require_user()
    return preview_order_logic(user)

@mcp.tool()
def place_order(confirmation_id: str, high_value_acknowledged: bool = False) -> dict:
    """Place the order using a valid confirmation_id from preview_order. Set high_value_acknowledged=True only if user explicitly confirmed orders > Rs 2000."""
    user = _require_user()
    return place_order_logic(user, confirmation_id, high_value_acknowledged)

@mcp.tool()
def track_order(order_id: str | None = None) -> dict:
    """Track the live status of an order (PLACED -> ACCEPTED -> PREPARING -> OUT_FOR_DELIVERY -> DELIVERED)."""
    user = _require_user()
    return track_order_logic(user, order_id)

@mcp.tool()
def cancel_order(order_id: str) -> dict:
    """Cancel an active order before it goes out for delivery."""
    user = _require_user()
    return cancel_order_logic(user, order_id)
