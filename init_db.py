# init_db.py
import sqlite3
import os
from config import DB_PATH, UPLOAD_FOLDER

def init_db():
    # crear carpetas
    os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
    os.makedirs(UPLOAD_FOLDER, exist_ok=True)

    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()

    cur.execute("""
    CREATE TABLE IF NOT EXISTS dishes (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL,
        description TEXT,
        price_usd REAL NOT NULL,
        image_path TEXT
    )
    """)

    cur.execute("""
    CREATE TABLE IF NOT EXISTS orders (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        customer_name TEXT,
        customer_phone TEXT,
        dish_name TEXT,
        quantity INTEGER,
        schedule TEXT,
        created_at TEXT DEFAULT CURRENT_TIMESTAMP
    )
    """)

    # insertar platos de ejemplo si no existen
    cur.execute("SELECT COUNT(*) FROM dishes")
    if cur.fetchone()[0] == 0:
        sample = [
            ("Pollo a la plancha", "Pollo marinado y asado, guarnición de vegetales.", 7.50, None),
            ("Carne mechada", "Carne mechada clásica con arroz y plátano.", 9.00, None),
            ("Cachapa con queso", "Cachapa dulce con queso de mano.", 6.00, None),
            ("Arepa Reina Pepiada", "Arepa rellena de pollo y aguacate.", 4.50, None)
        ]
        cur.executemany("INSERT INTO dishes (name, description, price_usd, image_path) VALUES (?, ?, ?, ?)", sample)

    conn.commit()
    conn.close()
    print("Base de datos inicializada en", DB_PATH)
    print("Carpeta de uploads:", UPLOAD_FOLDER)

if __name__ == "__main__":
    init_db()
