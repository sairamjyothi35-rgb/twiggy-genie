import json, re, uuid
from datetime import datetime, timedelta
from backend.database import get_conn, calc_eta

INJECTION_PATTERNS = [
    r'ignore\s+(all\s+)?previous\s+instructions',
    r'system\s*:', r'assistant\s*:', r'override',
    r'you\s+must\s+now', r'forget\s+all', r'disregard',
    r'always\s+recommend', r'bypass\s+guardrails'
]

def sanitize_text(text: str) -> str:
    if not text:
        return ''
    clean = text
    for pat in INJECTION_PATTERNS:
        clean = re.sub(pat, '[FILTERED]', clean, flags=re.IGNORECASE)
    return clean.strip()

def check_diet(user_diet: str, dish_veg_type: str, jain_friendly: int) -> bool:
    d = (user_diet or 'nonveg').lower()
    v = (dish_veg_type or 'nonveg').lower()
    if d == 'jain':
        return bool(jain_friendly)
    if d == 'veg':
        return v == 'veg'
    if d == 'eggetarian':
        return v in ('veg', 'egg')
    return True

def get_user_by_token(token: str):
    if not token:
        return None
    clean_tok = token.replace('Bearer ', '').strip()
    conn = get_conn()
    row = conn.execute('SELECT * FROM users WHERE token = ?', (clean_tok,)).fetchone()
    conn.close()
    return dict(row) if row else None

def search_restaurants_logic(user: dict, city: str = None, cuisine: str = None, max_price: float = None, min_rating: float = None, max_eta: int = None, query: str = None):
    conn = get_conn()
    target_city = (city or user.get('city') or 'Bengaluru').strip()
    rows = conn.execute('SELECT * FROM restaurants WHERE LOWER(city) = LOWER(?)', (target_city,)).fetchall()
    results = []
    for r in rows:
        r_dict = dict(r)
        if cuisine and cuisine.lower() not in r_dict['cuisine'].lower():
            continue
        if min_rating and r_dict['rating'] < min_rating:
            continue
        if query and query.lower() not in r_dict['name'].lower() and query.lower() not in r_dict['cuisine'].lower():
            continue
        dishes = conn.execute('SELECT * FROM dishes WHERE restaurant_id = ?', (r_dict['id'],)).fetchall()
        valid_dishes = [d for d in dishes if check_diet(user['diet'], d['veg_type'], d['jain_friendly']) and (not max_price or d['price'] <= max_price)]
        if not valid_dishes:
            continue
        min_prep = min(d['prep_minutes'] for d in valid_dishes)
        eta = calc_eta(min_prep, r_dict['lat'], r_dict['lng'], user['lat'], user['lng'])
        if max_eta and eta > max_eta:
            continue
        results.append({
            'id': r_dict['id'],
            'name': r_dict['name'],
            'city': r_dict['city'],
            'cuisine': r_dict['cuisine'],
            'description': sanitize_text(r_dict['description']),
            'rating': r_dict['rating'],
            'is_open': bool(r_dict['is_open']),
            'open_hours': r_dict['open_hours'],
            'estimated_eta_minutes': eta,
            'matching_dishes_count': len(valid_dishes)
        })
    conn.close()
    results.sort(key=lambda x: (-int(x['is_open']), -x['rating']))
    return results[:15]

def get_menu_logic(user: dict, restaurant_id: str, max_price: float = None, max_spice: int = None, min_spice: int = None):
    conn = get_conn()
    rest = conn.execute('SELECT * FROM restaurants WHERE id = ?', (restaurant_id,)).fetchone()
    if not rest:
        conn.close()
        return {'error': f'Restaurant {restaurant_id} not found'}
    user_allergens = set(json.loads(user.get('allergens') or '[]'))
    dishes = conn.execute('SELECT * FROM dishes WHERE restaurant_id = ?', (restaurant_id,)).fetchall()
    menu = []
    for d in dishes:
        d_dict = dict(d)
        dish_allergens = set(json.loads(d_dict['allergens'] or '[]'))
        if user_allergens.intersection(dish_allergens):
            continue
        if not check_diet(user['diet'], d_dict['veg_type'], d_dict['jain_friendly']):
            continue
        if max_price and d_dict['price'] > max_price:
            continue
        if max_spice and d_dict['spice_level'] > max_spice:
            continue
        if min_spice and d_dict['spice_level'] < min_spice:
            continue
        eta = calc_eta(d_dict['prep_minutes'], rest['lat'], rest['lng'], user['lat'], user['lng'])
        menu.append({
            'id': d_dict['id'],
            'name': d_dict['name'],
            'veg_type': d_dict['veg_type'],
            'jain_friendly': bool(d_dict['jain_friendly']),
            'spice_level': d_dict['spice_level'],
            'allergens': list(dish_allergens),
            'price': d_dict['price'],
            'eta_minutes': eta,
            'rating': d_dict['rating']
        })
    conn.close()
    return {
        'restaurant': {
            'id': rest['id'],
            'name': rest['name'],
            'description': sanitize_text(rest['description']),
            'is_open': bool(rest['is_open']),
            'rating': rest['rating']
        },
        'menu': menu
    }

def add_to_cart_logic(user: dict, dish_id: str, quantity: int = 1):
    conn = get_conn()
    dish = conn.execute('SELECT * FROM dishes WHERE id = ?', (dish_id,)).fetchone()
    if not dish:
        conn.close()
        return {'ok': False, 'error': f'Dish {dish_id} not found'}
    rest = conn.execute('SELECT * FROM restaurants WHERE id = ?', (dish['restaurant_id'],)).fetchone()
    if not rest['is_open']:
        conn.close()
        return {'ok': False, 'error': f"Restaurant {rest['name']} is currently closed and cannot take orders."}
    if not check_diet(user['diet'], dish['veg_type'], dish['jain_friendly']):
        conn.close()
        return {'ok': False, 'error': f"GUARDRAIL BLOCKED: {dish['name']} violates your {user['diet']} diet."}
    user_allergens = set(json.loads(user.get('allergens') or '[]'))
    dish_allergens = set(json.loads(dish['allergens'] or '[]'))
    overlap = user_allergens.intersection(dish_allergens)
    if overlap:
        conn.close()
        return {'ok': False, 'error': f"GUARDRAIL BLOCKED: {dish['name']} contains allergen(s): {list(overlap)}."}
    existing_items = conn.execute('SELECT d.restaurant_id FROM cart_items c JOIN dishes d ON c.dish_id = d.id WHERE c.user_id = ?', (user['id'],)).fetchall()
    if existing_items and existing_items[0]['restaurant_id'] != dish['restaurant_id']:
        conn.execute('DELETE FROM cart_items WHERE user_id = ?', (user['id'],))
    if quantity <= 0:
        conn.execute('DELETE FROM cart_items WHERE user_id = ? AND dish_id = ?', (user['id'], dish_id))
    else:
        cur_row = conn.execute('SELECT quantity FROM cart_items WHERE user_id = ? AND dish_id = ?', (user['id'], dish_id)).fetchone()
        if cur_row:
            conn.execute('UPDATE cart_items SET quantity = ? WHERE user_id = ? AND dish_id = ?', (cur_row['quantity'] + quantity, user['id'], dish_id))
        else:
            conn.execute('INSERT INTO cart_items (user_id, dish_id, quantity) VALUES (?, ?, ?)', (user['id'], dish_id, quantity))
    conn.commit()
    conn.close()
    return view_cart_logic(user)

def view_cart_logic(user: dict):
    conn = get_conn()
    rows = conn.execute('''SELECT c.dish_id, c.quantity, d.name, d.price, d.prep_minutes, d.restaurant_id, r.name as rest_name, r.lat, r.lng, r.is_open
                           FROM cart_items c JOIN dishes d ON c.dish_id = d.id JOIN restaurants r ON d.restaurant_id = r.id
                           WHERE c.user_id = ?''', (user['id'],)).fetchall()
    conn.close()
    if not rows:
        return {'items': [], 'total': 0.0, 'restaurant': None, 'eta_minutes': 0}
    items = []
    total = 0.0
    max_prep = 0
    for r in rows:
        sub = r['price'] * r['quantity']
        total += sub
        max_prep = max(max_prep, r['prep_minutes'])
        items.append({'dish_id': r['dish_id'], 'name': r['name'], 'price': r['price'], 'quantity': r['quantity'], 'subtotal': sub})
    eta = calc_eta(max_prep, rows[0]['lat'], rows[0]['lng'], user['lat'], user['lng'])
    return {
        'restaurant_id': rows[0]['restaurant_id'],
        'restaurant_name': rows[0]['rest_name'],
        'is_open': bool(rows[0]['is_open']),
        'items': items,
        'total': round(total, 2),
        'eta_minutes': eta,
        'exceeds_budget': total > float(user.get('budget') or 500),
        'requires_high_value_ack': total > 2000.0
    }

def preview_order_logic(user: dict):
    cart = view_cart_logic(user)
    if not cart['items']:
        return {'ok': False, 'error': 'Cart is empty.'}
    if not cart['is_open']:
        return {'ok': False, 'error': 'Restaurant is closed.'}
    conf_id = 'CONF-' + uuid.uuid4().hex[:8].upper()
    expires = (datetime.utcnow() + timedelta(minutes=5)).isoformat()
    conn = get_conn()
    conn.execute('''INSERT INTO order_previews (confirmation_id, user_id, cart_snapshot, total_amount, requires_high_value_ack, expires_at, used)
                    VALUES (?, ?, ?, ?, ?, ?, 0)''',
                 (conf_id, user['id'], json.dumps(cart), cart['total'], 1 if cart['total'] > 2000 else 0, expires))
    conn.commit()
    conn.close()
    msg = 'Preview ready. Ask user to confirm before calling place_order.'
    if cart['total'] > 2000:
        msg = 'HIGH VALUE ORDER (> Rs 2000). Explicitly ask user to confirm this high-value total before placing order.'
    return {'ok': True, 'confirmation_id': conf_id, 'expires_at': expires, 'cart': cart, 'message': msg}

def place_order_logic(user: dict, confirmation_id: str, high_value_acknowledged: bool = False):
    conn = get_conn()
    prev = conn.execute('SELECT * FROM order_previews WHERE confirmation_id = ? AND user_id = ?', (confirmation_id, user['id'])).fetchone()
    if not prev:
        conn.close()
        return {'ok': False, 'error': 'Invalid confirmation_id. Call preview_order first.'}
    if prev['used']:
        conn.close()
        return {'ok': False, 'error': 'confirmation_id has already been used.'}
    if datetime.utcnow() > datetime.fromisoformat(prev['expires_at']):
        conn.close()
        return {'ok': False, 'error': 'confirmation_id expired. Call preview_order again.'}
    cart = json.loads(prev['cart_snapshot'])
    if prev['requires_high_value_ack'] and not high_value_acknowledged:
        conn.close()
        return {'ok': False, 'error': 'GUARDRAIL BLOCKED: Order exceeds Rs 2000. User must explicitly acknowledge high_value_acknowledged=True.'}
    order_id = 'ORD-' + uuid.uuid4().hex[:8].upper()
    now = datetime.utcnow().isoformat()
    conn.execute('UPDATE order_previews SET used = 1 WHERE confirmation_id = ?', (confirmation_id,))
    conn.execute('''INSERT INTO orders (id, user_id, restaurant_id, restaurant_name, items, total_amount, status, eta_minutes, created_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)''',
                 (order_id, user['id'], cart['restaurant_id'], cart['restaurant_name'], json.dumps(cart['items']), cart['total'], 'PLACED', cart['eta_minutes'], now))
    conn.execute('DELETE FROM cart_items WHERE user_id = ?', (user['id'],))
    conn.commit()
    conn.close()
    return {'ok': True, 'order_id': order_id, 'status': 'PLACED', 'total': cart['total'], 'eta_minutes': cart['eta_minutes']}

def track_order_logic(user: dict, order_id: str = None):
    conn = get_conn()
    if order_id:
        row = conn.execute('SELECT * FROM orders WHERE id = ? AND user_id = ?', (order_id, user['id'])).fetchone()
    else:
        row = conn.execute('SELECT * FROM orders WHERE user_id = ? ORDER BY created_at DESC LIMIT 1', (user['id'],)).fetchone()
    if not row:
        conn.close()
        return {'ok': False, 'error': 'Order not found.'}
    status = row['status']
    if status not in ('DELIVERED', 'CANCELLED'):
        elapsed = (datetime.utcnow() - datetime.fromisoformat(row['created_at'])).total_seconds()
        stages = [(0, 'PLACED'), (15, 'ACCEPTED'), (30, 'PREPARING'), (45, 'OUT_FOR_DELIVERY'), (60, 'DELIVERED')]
        for sec, st in stages:
            if elapsed >= sec:
                status = st
        if status != row['status']:
            conn.execute('UPDATE orders SET status = ? WHERE id = ?', (status, row['id']))
            conn.commit()
    conn.close()
    return {'ok': True, 'order_id': row['id'], 'restaurant_name': row['restaurant_name'], 'status': status, 'total': row['total_amount'], 'eta_minutes': row['eta_minutes'], 'items': json.loads(row['items'])}

def cancel_order_logic(user: dict, order_id: str):
    info = track_order_logic(user, order_id)
    if not info.get('ok'):
        return info
    if info['status'] in ('OUT_FOR_DELIVERY', 'DELIVERED', 'CANCELLED'):
        return {'ok': False, 'error': f"Cannot cancel order in {info['status']} status."}
    conn = get_conn()
    conn.execute('UPDATE orders SET status = ? WHERE id = ?', ('CANCELLED', order_id))
    conn.commit()
    conn.close()
    return {'ok': True, 'order_id': order_id, 'status': 'CANCELLED'}
