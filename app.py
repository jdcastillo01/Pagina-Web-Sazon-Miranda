import os
import json
from datetime import datetime
from urllib.parse import quote_plus
from flask import Flask, render_template, request, redirect, url_for, flash, session, abort, jsonify

from werkzeug.utils import secure_filename
from werkzeug.security import generate_password_hash, check_password_hash
from functools import wraps
from config import *
import requests

from config import GOOGLE_API_KEY, STORE_ADDRESS, DELIVERY_RATE_PER_KM



# -------------------------
# Configuración del servidor
# -------------------------

app = Flask(__name__)
app.secret_key = SECRET_KEY
os.makedirs(UPLOAD_FOLDER, exist_ok=True)
os.makedirs("data", exist_ok=True)

DISHES_FILE = "data/dishes.json"
ORDERS_FILE = "data/orders.json"

# -------------------------
# Decorador login_required
# -------------------------
def login_required(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        if not session.get("user_id"):
            return redirect(url_for("login", next=request.path))
        return fn(*args, **kwargs)
    return wrapper

# -------------------------
# Funciones auxiliares O helpers JSON
# -------------------------

def load_json(path):
    if not os.path.exists(path):
        return []
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)

def save_json(path, data):
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=4, ensure_ascii=False)

def get_new_id(items):
    if not items: return 1
    return max(i.get("id", 0) for i in items) + 1

def allowed_image(filename):
    return filename and filename.lower().endswith(("jpg", "jpeg", "png"))

# -------------------------
# Users helpers (JSON)
# -------------------------
USERS_FILE = os.path.join("data", "users.json")

def load_users():
    if not os.path.exists(USERS_FILE):
        return []
    with open(USERS_FILE, "r", encoding="utf-8") as f:
        try:
            return json.load(f)
        except Exception:
            return []

def save_users(users):
    os.makedirs(os.path.dirname(USERS_FILE), exist_ok=True)
    with open(USERS_FILE, "w", encoding="utf-8") as f:
        json.dump(users, f, indent=4, ensure_ascii=False)

def get_user_by_email(email):
    users = load_users()
    for u in users:
        if u.get("email","").lower() == (email or "").lower():
            return u
    return None

def get_user_by_id(uid):
    users = load_users()
    for u in users:
        if u.get("id") == uid:
            return u
    return None

def new_user_id():
    users = load_users()
    if not users:
        return 1
    return max(u.get("id",0) for u in users) + 1

# -------------------------
# Cart helpers (JSON)
# -------------------------
CART_FILE = os.path.join("data", "cart.json")

def load_cart():
    if not os.path.exists(CART_FILE):
        return {}
    with open(CART_FILE, "r", encoding="utf-8") as f:
        try:
            return json.load(f)
        except:
            return {}

def save_cart(cart):
    os.makedirs(os.path.dirname(CART_FILE) or ".", exist_ok=True)
    with open(CART_FILE, "w", encoding="utf-8") as f:
        json.dump(cart, f, indent=4, ensure_ascii=False)

def get_user_cart():
    uid = str(session.get("user_id"))
    cart = load_cart()
    return cart.get(uid, [])

def set_user_cart(items):
    uid = str(session.get("user_id"))
    cart = load_cart()
    cart[uid] = items
    save_cart(cart)
 
# -------------------------
# Rutas principales
# -------------------------

@app.route("/")
def home():
    return render_template("home.html")

@app.route("/menu")
def menu():
    dishes = load_json(DISHES_FILE)
    return render_template("menu.html", dishes=dishes)

# -------------------------
# Gestion de Session de Usuario
# -------------------------

# REGISTRO DE USUARIO
@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        name = request.form.get("name", "").strip()
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        password2 = request.form.get("password2", "")

        # validaciones
        if not name or not email or not password:
            flash("Completa todos los campos.", "error")
            return redirect(url_for("register"))

        if password != password2:
            flash("Las contraseñas no coinciden.", "error")
            return redirect(url_for("register"))

        if len(password) < 6:
            flash("La contraseña debe tener al menos 6 caracteres.", "error")
            return redirect(url_for("register"))

        if get_user_by_email(email):
            flash("Ya existe una cuenta con ese correo.", "error")
            return redirect(url_for("register"))

        # crear usuario
        users = load_users()
        user = {
            "id": new_user_id(),
            "name": name,
            "email": email,
            "password": generate_password_hash(password)
        }
        users.append(user)
        save_users(users)
        flash("Cuenta creada con éxito. Ya puedes iniciar sesión.", "success")
        return redirect(url_for("login"))

    # GET
    return render_template("register.html")

# LOGIN DE USUARIO
@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        email = request.form.get("email","").strip().lower()
        password = request.form.get("password","")

        user = get_user_by_email(email)
        if not user or not check_password_hash(user.get("password",""), password):
            flash("Correo o contraseña incorrectos.", "error")
            return redirect(url_for("login"))

        # login OK
        session.clear()
        session["user_id"] = user["id"]
        session["user_name"] = user.get("name")
        flash(f"Bienvenido, {user.get('name')}", "success")
        next_url = request.args.get("next")
        return redirect(next_url or url_for("menu"))

    return render_template("login.html")

@app.route("/logout")
def logout():
    session.pop("user_id", None)
    session.pop("user_name", None)
    flash("Has cerrado sesión.", "info")
    return redirect(url_for("home"))

# -------------------------
# Hacer pedido (desde modal)
# -------------------------

@app.route("/order", methods=["POST"])
def order():
    orders = load_json(ORDERS_FILE)

    name = request.form["name"]
    phone = request.form["phone"]
    dish = request.form["dish"]
    qty = int(request.form["qty"])
    schedule = request.form["schedule"]
    # extraer solo la fecha YYYY-MM-DD si viene en formato datetime-local
    date_only = schedule.split('T')[0] if 'T' in schedule else schedule

    orders.append({
        "id": get_new_id(orders),
        "customer_name": name,
        "customer_phone": phone,
        "dish_name": dish,
        "quantity": qty,
        "schedule": date_only,
        "created_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    })

    save_json(ORDERS_FILE, orders)

    text = (
        f"¡Hola Carmen!, ¡Tienes un nuevo pedido!%0A"
        f"Cliente: {quote_plus(name)}%0A"
        f"Teléfono: {quote_plus(phone)}%0A"
        f"El cliente desea: {quote_plus(dish)}, {qty} Seria la cantidad que desea%0A"
        f"Lo pidieron para el dia: {quote_plus(date_only)}"
    )

    wa_url = f"https://wa.me/{WHATSAPP_NUMBER}?text={text}"

    return redirect(wa_url)

@app.route("/thanks")
def thanks():
    return render_template("thanks.html")

# -------------------------
# ADMIN - LOGIN
# -------------------------

@app.route("/admin", methods=["GET", "POST"])
def admin():
    if request.method == "POST":
        if request.form["password"] == ADMIN_PASSWORD:
            session["admin"] = True
            return redirect(url_for("admin_dashboard_ver"))
        flash("Contraseña incorrecta")
        return redirect(url_for("admin"))

    return render_template("admin.html", logged=session.get("admin", False))

@app.route("/admin/dashboard")
def admin_dashboard():
    if not session.get("admin"):
        return redirect(url_for("admin"))
    return render_template("admin.html", logged=True)

# -------------------------
# ADMIN - GESTIÓN DE PEDIDOS
# -------------------------

@app.route("/admin/orders", methods=["GET", "POST"])
def admin_orders():
    if not session.get("admin"):
        return redirect(url_for("admin"))

    orders = load_json(ORDERS_FILE)

    if request.method == "POST":
        action = request.form["action"]
        order_id = int(request.form["id"])

        if action == "delete":
            orders = [o for o in orders if o["id"] != order_id]

        elif action == "edit":
            for o in orders:
                if o["id"] == order_id:
                    o["customer_name"] = request.form["name"]
                    o["customer_phone"] = request.form["phone"]
                    o["dish_name"] = request.form["dish"]
                    o["quantity"] = int(request.form["qty"])
                    o["schedule"] = request.form["schedule"]

        save_json(ORDERS_FILE, orders)

    return render_template("admin_orders.html", orders=orders)

# -------------------------
# ADMIN - CRUD PLATOS
# -------------------------

@app.route("/admin/dishes", methods=["GET", "POST"])
def admin_dishes():
    if not session.get("admin"):
        return redirect(url_for("admin"))

    dishes = load_json(DISHES_FILE)

    # Añadir plato
    if request.method == "POST" and request.form.get("action") == "add":
        name = request.form.get("name")
        desc = request.form.get("description")
        # prefiero admitir price_usd o price
        price = float(request.form.get("price_usd") or request.form.get("price") or 0)
        image = request.files.get("image")
        image_path = None

        if image and allowed_image(image.filename):
            filename = secure_filename(image.filename)
            file_path = os.path.join(UPLOAD_FOLDER, filename)
            image.save(file_path)
            image_path = f"uploads/{filename}"

        dishes.append({
            "id": get_new_id(dishes),
            "name": name,
            "description": desc,
            "price_usd": price,
            "image_path": image_path
        })

        save_json(DISHES_FILE, dishes)
        return redirect(url_for("admin_dishes"))

    # Editar / eliminar plato
    if request.method == "POST" and request.form.get("action") in ("edit", "delete"):
        dish_id = int(request.form.get("id"))

        if request.form.get("action") == "delete":
            dishes = [d for d in dishes if d["id"] != dish_id]
            save_json(DISHES_FILE, dishes)
            return redirect(url_for("admin_dishes"))

        if request.form.get("action") == "edit":
            for d in dishes:
                if d["id"] == dish_id:
                    d["name"] = request.form.get("name")
                    d["description"] = request.form.get("description")
                    d["price_usd"] = float(request.form.get("price_usd") or request.form.get("price") or 0)

                    image = request.files.get("image")
                    if image and allowed_image(image.filename):
                        filename = secure_filename(image.filename)
                        file_path = os.path.join(UPLOAD_FOLDER, filename)
                        image.save(file_path)
                        d["image_path"] = f"uploads/{filename}"

            save_json(DISHES_FILE, dishes)
            return redirect(url_for("admin_dishes"))

    return render_template("admin_dishes.html", dishes=dishes)

@app.route("/admin/dashboard_ver")
def admin_dashboard_ver():
    if not session.get("admin"):
        return redirect(url_for("admin"))

    orders = load_json(ORDERS_FILE)
    dishes = load_json(DISHES_FILE)

    today_str = datetime.now().strftime("%Y-%m-%d")
    today_orders = [o for o in orders if o["created_at"].startswith(today_str)]

    stats = {
        "today": len(today_orders),
        "total": len(orders),
        "dishes": len(dishes)
    }

    return render_template("admin_dashboard_ver.html", logged=True, stats=stats)

# ------------------------
#       CARRITO
# ------------------------

@app.route("/add_to_cart", methods=["POST"])
@login_required
def add_to_cart():
    try:
        dish_id = request.form.get("dish_id")
        qty = int(request.form.get("qty", 1))
    except Exception:
        return jsonify({"error": "Datos inválidos"}), 400

    if not dish_id:
        return jsonify({"error": "Dish ID missing"}), 400

    # cargar platos desde el JSON central
    dishes = load_json(DISHES_FILE)

    # buscar plato por id (comparando como str/int)
    dish = next((d for d in dishes if str(d.get("id")) == str(dish_id)), None)
    if not dish:
        return jsonify({"error": "Dish not found"}), 404

    # obtener carrito del usuario (lista de objetos {dish_id, qty})
    cart_items = get_user_cart()  # devuelve lista

    # si no existe, iniciar lista
    if cart_items is None:
        cart_items = []

    # buscar item en la lista por dish_id
    found = False
    for item in cart_items:
        if str(item.get("dish_id")) == str(dish_id):
            item["qty"] = int(item.get("qty", 0)) + qty
            found = True
            break

    if not found:
        cart_items.append({
            "dish_id": int(dish_id),
            "qty": qty
        })

    # guardar carrito del usuario
    set_user_cart(cart_items)

    return jsonify({"success": True, "count": sum(i.get("qty",0) for i in cart_items)})




@app.route("/cart")
@login_required
def cart():
    cart_items = get_user_cart()
    dishes = load_json(DISHES_FILE)

    display_items = []
    subtotal = 0.0

    for item in cart_items:
        # buscar plato por id
        dish = next((d for d in dishes if d.get("id") == item.get("dish_id")), None)
        if not dish:
            continue

        # precio - manejar distintos nombres de campo
        price = float(dish.get("price_usd") or dish.get("price") or 0)
        qty = int(item.get("qty", 0))
        total_price = price * qty
        subtotal += total_price

        # imagen
        image_path = dish.get("image_path") or dish.get("image") or ""
        if image_path:
            # si la ruta ya contiene "uploads/" o "static/" la tratamos igualmente
            if image_path.startswith("static/"):
                image_url = url_for('static', filename=image_path.replace("static/", ""))
            else:
                image_url = url_for('static', filename=image_path)
        else:
            image_url = url_for('static', filename='uploads/placeholder.jpg')  # asegúrate de tener un placeholder

        display_items.append({
            "id": dish.get("id"),
            "name": dish.get("name"),
            "image": image_url,
            "price": price,
            "qty": qty,
            "total": total_price
        })

    return render_template("cart.html", items=display_items, subtotal=subtotal)


@app.route("/update_cart", methods=["POST"])
@login_required
def update_cart():
    try:
        dish_id = int(request.form.get("dish_id"))
        qty = int(request.form.get("qty"))
    except Exception:
        flash("Datos inválidos.", "error")
        return redirect(url_for("cart"))

    cart_items = get_user_cart()

    for item in cart_items:
        if item.get("dish_id") == dish_id:
            item["qty"] = qty
            break

    set_user_cart(cart_items)
    return redirect(url_for("cart"))


@app.route("/remove_cart/<int:dish_id>")
@login_required
def remove_cart(dish_id):
    cart_items = get_user_cart()
    cart_items = [i for i in cart_items if i.get("dish_id") != dish_id]
    set_user_cart(cart_items)
    return redirect(url_for("cart"))


@app.route("/clear_cart")
@login_required
def clear_cart():
    set_user_cart([])
    return redirect(url_for("cart"))




# -------------------------
# Delivery
# -------------------------
 

@app.route("/calculate_delivery", methods=["POST"])
@login_required
def calculate_delivery():
    data = request.get_json() or {}
    address = data.get("address", "").lower()

    if not address:
        return {"error": "Dirección vacía"}, 400

    # Zonas offline
    if "cerca" in address:
        cost = 3
        dist = 2
    elif "media" in address:
        cost = 5
        dist = 5
    else:
        cost = 8
        dist = 10

    return {
        "distance_km": dist,
        "delivery_cost": cost
    }




@app.route("/create_stripe_session", methods=["POST"])
@login_required
def create_stripe_session():
    """
    Crea una sesión de Stripe Checkout.
    EL FRONT debe enviar JSON: {items: [{name, unit_amount, quantity}], success_url, cancel_url}
    Aquí se usará el subtotal calculado.
    """
    payload = request.get_json() or {}
    items = payload.get("items", [])
    success_url = payload.get("success_url") or url_for('thanks', _external=True)
    cancel_url = payload.get("cancel_url") or url_for('cart', _external=True)

    stripe_items = []
    for it in items:
        stripe_items.append({
            "price_data": {
                "currency": "usd",
                "product_data": {"name": it.get("name")},
                "unit_amount": int(float(it.get("unit_amount")) * 100)
            },
            "quantity": int(it.get("quantity",1))
        })

    try:
        session_stripe = stripe.checkout.Session.create(
            payment_method_types=["card"],
            line_items=stripe_items,
            mode="payment",
            success_url=success_url + "?session_id={CHECKOUT_SESSION_ID}",
            cancel_url=cancel_url
        )
        return {"id": session_stripe.id, "url": session_stripe.url}
    except Exception as e:
        return {"error": str(e)}, 500



# -------------------------
# PAGOS
# -------------------------

@app.route("/checkout", methods=["POST"])
@login_required
def checkout():
    data = request.get_json() or {}

    items = data.get("items", [])
    address = data.get("address", "")
    payment = data.get("payment_method", "")
    delivery_cost = float(data.get("delivery_cost", 0))
    order_date = data.get("order_date", "")

    message = "¡Hola Carmen! Tienes un nuevo pedido!%0A%0A"
    message += "Aquí está el detalle:%0A%0A"

    subtotal = 0

    for it in items:
        price = float(it["price"])
        qty = int(it["qty"])
        total_item = price * qty
        subtotal += total_item

        message += (
            f"{it['name']} x{qty} — ${price} c/u%0A"
            
        )

    grand_total = subtotal + delivery_cost

    message += f"Subtotal: ${subtotal:.2f}%0A"
    message += f"Delivery: ${delivery_cost:.2f}%0A"
    message += f"TOTAL DEL PEDIDO: ${grand_total:.2f}%0A%0A"
    message += f"El pedido sería para el día: {order_date}%0A"
    message += f"Método de pago: {payment}%0A"
    message += f"Dirección: {address}%0A"

    phone = "584243680742"
    wa_url = f"https://wa.me/{phone}?text={message}"

    return {"next": "wa", "url": wa_url}





# -------------------------

# Run
# -------------------------
 
if __name__ == "__main__":
    app.run(debug=True)
