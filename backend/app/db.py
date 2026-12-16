import os
import sqlite3
import json
import random
from contextvars import ContextVar
from typing import Optional, List, Dict, Any
from contextlib import contextmanager

from .catalog import PRODUCTS, CATEGORIES, get_level

DEFAULT_DB = os.path.join(os.path.dirname(__file__), "..", "..", "data", "game.db")


_session_db_path: ContextVar = ContextVar("session_db_path", default=None)


def set_session_db_path(path):
    """Отдельная база игры для текущего посетителя (сессия по cookie)."""
    return _session_db_path.set(path)


def reset_session_db_path(token):
    _session_db_path.reset(token)


def get_db_path() -> str:
    return _session_db_path.get() or os.environ.get("GAME_DB", DEFAULT_DB)


@contextmanager
def get_conn():
    path = get_db_path()
    directory = os.path.dirname(os.path.abspath(path))
    os.makedirs(directory, exist_ok=True)
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
    finally:
        conn.close()


def _seed_starter_inventory(conn):
    """Стартовый запас примерно на день продаж, чтобы первый день не был пустым."""
    for product in PRODUCTS:
        qty = product.base_demand
        conn.execute(
            "INSERT INTO inventory (product_id, qty, buy_price, expiry_day) VALUES (?, ?, ?, ?)",
            (product.id, qty, product.base_buy_price, 1 + product.shelf_life),
        )


def _seed_prices(conn):
    for product in PRODUCTS:
        conn.execute(
            "INSERT OR IGNORE INTO product_prices (product_id, price) VALUES (?, ?)",
            (product.id, product.base_sell_price),
        )


def init_db():
    with get_conn() as conn:
        conn.executescript("""
        CREATE TABLE IF NOT EXISTS game_state (
            id INTEGER PRIMARY KEY CHECK (id = 1),
            seed INTEGER NOT NULL,
            day INTEGER NOT NULL DEFAULT 1,
            cash REAL NOT NULL DEFAULT 100000,
            reputation INTEGER NOT NULL DEFAULT 50,
            level INTEGER NOT NULL DEFAULT 1,
            total_revenue REAL NOT NULL DEFAULT 0,
            total_profit REAL NOT NULL DEFAULT 0,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP,
            updated_at TEXT DEFAULT CURRENT_TIMESTAMP
        );
        CREATE TABLE IF NOT EXISTS inventory (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            product_id TEXT NOT NULL,
            qty INTEGER NOT NULL,
            buy_price REAL NOT NULL,
            expiry_day INTEGER NOT NULL,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP
        );
        CREATE TABLE IF NOT EXISTS product_prices (
            product_id TEXT PRIMARY KEY,
            price REAL NOT NULL
        );
        CREATE TABLE IF NOT EXISTS orders (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            supplier_id TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'in_transit',
            order_day INTEGER NOT NULL,
            arrive_day INTEGER NOT NULL,
            total_cost REAL NOT NULL,
            items_json TEXT NOT NULL,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP
        );
        CREATE TABLE IF NOT EXISTS daily_reports (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            day INTEGER NOT NULL UNIQUE,
            event_id TEXT,
            event_name TEXT,
            traffic_factor REAL,
            revenue REAL,
            cogs REAL,
            rent REAL,
            writeoffs REAL,
            net_profit REAL,
            sold_qty INTEGER,
            missed_qty INTEGER,
            rep_change INTEGER,
            automation_actions_json TEXT,
            demand_factors_json TEXT,
            sales_json TEXT,
            cash_after REAL,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP
        );
        CREATE TABLE IF NOT EXISTS adaptation_weights (
            category TEXT PRIMARY KEY,
            weight REAL NOT NULL DEFAULT 1.0,
            updated_at TEXT DEFAULT CURRENT_TIMESTAMP
        );
        CREATE TABLE IF NOT EXISTS adaptation_log (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            day INTEGER NOT NULL,
            category TEXT NOT NULL,
            old_weight REAL NOT NULL,
            new_weight REAL NOT NULL,
            reason TEXT NOT NULL,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP
        );
        CREATE TABLE IF NOT EXISTS operations (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            day INTEGER NOT NULL,
            type TEXT NOT NULL,
            store TEXT NOT NULL,
            product_id TEXT,
            qty INTEGER NOT NULL DEFAULT 0,
            unit_price REAL NOT NULL DEFAULT 0,
            amount REAL NOT NULL DEFAULT 0,
            cash_delta REAL NOT NULL DEFAULT 0,
            stock_delta INTEGER NOT NULL DEFAULT 0,
            note TEXT NOT NULL DEFAULT '',
            created_at TEXT DEFAULT CURRENT_TIMESTAMP
        );
        CREATE TABLE IF NOT EXISTS automation_rules (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            product_id TEXT NOT NULL,
            rule_type TEXT NOT NULL,
            enabled INTEGER NOT NULL DEFAULT 0,
            config_json TEXT NOT NULL,
            UNIQUE(product_id, rule_type)
        );
        """)
        cur = conn.execute(
            "INSERT OR IGNORE INTO game_state (id, seed, day, cash, reputation, level, total_revenue, total_profit) "
            "VALUES (1, 42, 1, 100000, 50, 1, 0, 0)"
        )
        for category in CATEGORIES:
            conn.execute(
                "INSERT OR IGNORE INTO adaptation_weights (category, weight) VALUES (?, 1.0)",
                (category,),
            )
        cols = [r[1] for r in conn.execute("PRAGMA table_info(game_state)").fetchall()]
        if "player_money" not in cols:
            conn.execute("ALTER TABLE game_state ADD COLUMN player_money REAL NOT NULL DEFAULT 0")
        _seed_prices(conn)
        if cur.rowcount == 1:
            _seed_starter_inventory(conn)
            _seed_opening_operations(conn)
        conn.commit()


def _seed_opening_operations(conn):
    conn.execute(
        "INSERT INTO operations (day, type, store, product_id, qty, unit_price, amount, cash_delta, stock_delta, note) "
        "VALUES (1, 'opening_cash', 'Ларёк', NULL, 0, 0, 100000, 100000, 0, 'Стартовый капитал магазина')")
    for product in PRODUCTS:
        conn.execute(
            "INSERT INTO operations (day, type, store, product_id, qty, unit_price, amount, cash_delta, stock_delta, note) "
            "VALUES (1, 'opening_stock', 'Ларёк', ?, ?, ?, ?, 0, ?, 'Стартовый запас на полках')",
            (product.id, product.base_demand, product.base_buy_price,
             round(product.base_demand * product.base_buy_price, 2), product.base_demand))


def record_operation(day: int, type_: str, store: str, product_id=None, qty: int = 0,
                     unit_price: float = 0, amount: float = 0, cash_delta: float = 0,
                     stock_delta: int = 0, note: str = ""):
    with get_conn() as conn:
        conn.execute(
            "INSERT INTO operations (day, type, store, product_id, qty, unit_price, amount, cash_delta, stock_delta, note) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (day, type_, store, product_id, qty, round(unit_price, 2), round(amount, 2),
             round(cash_delta, 2), stock_delta, note))
        conn.commit()


def get_operations(search: str = "", type_: str = "", product_id: str = "",
                   store: str = "", limit: int = 50, offset: int = 0) -> Dict[str, Any]:
    where, params = [], []
    if search:
        matched = [prod.id for prod in PRODUCTS if search.lower() in prod.name.lower()]
        clause = "(note LIKE ? OR product_id LIKE ? OR type LIKE ? OR store LIKE ?"
        params += [f"%{search}%"] * 4
        if matched:
            clause += " OR product_id IN (%s)" % ",".join("?" * len(matched))
            params += matched
        where.append(clause + ")")
    if type_:
        where.append("type = ?"); params.append(type_)
    if product_id:
        where.append("product_id = ?"); params.append(product_id)
    if store:
        where.append("store = ?"); params.append(store)
    clause = ("WHERE " + " AND ".join(where)) if where else ""
    with get_conn() as conn:
        total = conn.execute(f"SELECT COUNT(*) AS c FROM operations {clause}", params).fetchone()["c"]
        rows = conn.execute(
            f"SELECT * FROM operations {clause} ORDER BY id DESC LIMIT ? OFFSET ?",
            params + [limit, offset]).fetchall()
        sums = conn.execute(
            f"SELECT COALESCE(SUM(cash_delta),0) AS cash_sum, COALESCE(SUM(amount),0) AS amount_sum "
            f"FROM operations {clause}", params).fetchone()
    names = {p.id: p.name for p in PRODUCTS}
    items = []
    for r in rows:
        d = dict(r)
        d["product_name"] = names.get(d["product_id"], "")
        items.append(d)
    return {"items": items, "total": total, "cash_sum": round(sums["cash_sum"], 2),
            "amount_sum": round(sums["amount_sum"], 2)}


def reconciliation() -> Dict[str, Any]:
    state = get_game_state()
    with get_conn() as conn:
        cash_ops = conn.execute("SELECT COALESCE(SUM(cash_delta),0) AS s FROM operations").fetchone()["s"]
        withdrawn = conn.execute(
            "SELECT COALESCE(SUM(amount),0) AS s FROM operations WHERE type='withdraw'").fetchone()["s"]
        stock_rows = conn.execute(
            "SELECT product_id, SUM(stock_delta) AS s FROM operations "
            "WHERE product_id IS NOT NULL GROUP BY product_id").fetchall()
    stock_ops = {r["product_id"]: int(r["s"]) for r in stock_rows}
    inventory = {}
    for item in get_inventory():
        inventory[item["product_id"]] = inventory.get(item["product_id"], 0) + item["qty"]
    stock_diff = {pid: stock_ops.get(pid, 0) - inventory.get(pid, 0)
                  for pid in set(stock_ops) | set(inventory)}
    return {
        "cash_by_operations": round(cash_ops, 2),
        "cash_actual": round(state["cash"], 2),
        "cash_diff": round(cash_ops - state["cash"], 2),
        "player_money_by_operations": round(withdrawn, 2),
        "player_money_actual": round(state.get("player_money", 0), 2),
        "player_money_diff": round(withdrawn - state.get("player_money", 0), 2),
        "stock_diff": {k: v for k, v in stock_diff.items() if v != 0},
        "operations_count": get_operations(limit=1)["total"],
    }


def get_game_state() -> Dict[str, Any]:
    init_db()
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM game_state WHERE id = 1").fetchone()
        return dict(row)


def update_game_state(**kwargs):
    with get_conn() as conn:
        sets = ", ".join(f"{k} = ?" for k in kwargs)
        vals = list(kwargs.values()) + [1]
        conn.execute(f"UPDATE game_state SET {sets}, updated_at = CURRENT_TIMESTAMP WHERE id = ?", vals)
        conn.commit()


def get_inventory() -> List[Dict[str, Any]]:
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT * FROM inventory WHERE qty > 0 ORDER BY product_id, expiry_day, id"
        ).fetchall()
        return [dict(r) for r in rows]


def add_inventory(product_id: str, qty: int, buy_price: float, expiry_day: int):
    with get_conn() as conn:
        conn.execute(
            "INSERT INTO inventory (product_id, qty, buy_price, expiry_day) VALUES (?, ?, ?, ?)",
            (product_id, qty, buy_price, expiry_day),
        )
        conn.commit()


def consume_inventory(product_id: str, qty: int) -> float:
    """Списание FIFO по сроку годности, возвращает себестоимость списанного."""
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT id, qty, buy_price FROM inventory WHERE product_id = ? AND qty > 0 ORDER BY expiry_day, id",
            (product_id,),
        ).fetchall()
        total_cost = 0.0
        remaining = qty
        for row in rows:
            if remaining <= 0:
                break
            take = min(row["qty"], remaining)
            total_cost += take * row["buy_price"]
            new_qty = row["qty"] - take
            if new_qty == 0:
                conn.execute("DELETE FROM inventory WHERE id = ?", (row["id"],))
            else:
                conn.execute("UPDATE inventory SET qty = ? WHERE id = ?", (new_qty, row["id"]))
            remaining -= take
        conn.commit()
        return round(total_cost, 2)


def writeoff_expired(current_day: int) -> Dict[str, Any]:
    """Партии со сроком раньше текущего дня списываются в убыток."""
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT product_id, qty, buy_price FROM inventory WHERE expiry_day < ?",
            (current_day,),
        ).fetchall()
        total_qty = 0
        total_cost = 0.0
        by_product: Dict[str, int] = {}
        by_product_cost: Dict[str, float] = {}
        for row in rows:
            total_cost += row["qty"] * row["buy_price"]
            total_qty += row["qty"]
            by_product[row["product_id"]] = by_product.get(row["product_id"], 0) + row["qty"]
            by_product_cost[row["product_id"]] = round(
                by_product_cost.get(row["product_id"], 0) + row["qty"] * row["buy_price"], 2)
        if total_qty > 0:
            conn.execute("DELETE FROM inventory WHERE expiry_day < ?", (current_day,))
            conn.commit()
        return {"qty": total_qty, "cost": round(total_cost, 2), "by_product": by_product, "by_product_cost": by_product_cost}


def get_prices() -> Dict[str, float]:
    init_db()
    with get_conn() as conn:
        rows = conn.execute("SELECT product_id, price FROM product_prices").fetchall()
        prices = {r["product_id"]: r["price"] for r in rows}
    for product in PRODUCTS:
        prices.setdefault(product.id, product.base_sell_price)
    return prices


def set_price(product_id: str, price: float):
    with get_conn() as conn:
        conn.execute(
            "INSERT INTO product_prices (product_id, price) VALUES (?, ?) "
            "ON CONFLICT(product_id) DO UPDATE SET price = excluded.price",
            (product_id, round(price, 2)),
        )
        conn.commit()


def get_orders() -> List[Dict[str, Any]]:
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT * FROM orders WHERE status = 'in_transit' ORDER BY arrive_day, id"
        ).fetchall()
        result = []
        for r in rows:
            d = dict(r)
            d["items"] = json.loads(d["items_json"])
            result.append(d)
        return result


def create_order(supplier_id: str, items: List[Dict[str, Any]], order_day: int,
                 arrive_day: int, total_cost: float) -> int:
    with get_conn() as conn:
        cur = conn.execute(
            "INSERT INTO orders (supplier_id, order_day, arrive_day, total_cost, items_json) VALUES (?, ?, ?, ?, ?)",
            (supplier_id, order_day, arrive_day, total_cost, json.dumps(items, ensure_ascii=False)),
        )
        conn.commit()
        return cur.lastrowid


def cancel_order(order_id: int) -> bool:
    with get_conn() as conn:
        cur = conn.execute(
            "UPDATE orders SET status = 'cancelled' WHERE id = ? AND status = 'in_transit'",
            (order_id,),
        )
        conn.commit()
        return cur.rowcount == 1


def arrive_orders(current_day: int) -> List[Dict[str, Any]]:
    """Заказы, чей день прибытия наступил, попадают на склад партиями."""
    arrived = []
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT * FROM orders WHERE status = 'in_transit' AND arrive_day <= ? ORDER BY id",
            (current_day,),
        ).fetchall()
        for row in rows:
            items = json.loads(row["items_json"])
            for item in items:
                product = next(p for p in PRODUCTS if p.id == item["product_id"])
                conn.execute(
                    "INSERT INTO inventory (product_id, qty, buy_price, expiry_day) VALUES (?, ?, ?, ?)",
                    (item["product_id"], item["qty"], item["buy_price"], current_day + product.shelf_life),
                )
            conn.execute("UPDATE orders SET status = 'arrived' WHERE id = ?", (row["id"],))
            arrived.append({"id": row["id"], "supplier_id": row["supplier_id"], "items": items})
        conn.commit()
    return arrived


def save_daily_report(report: Dict[str, Any]):
    with get_conn() as conn:
        conn.execute("""
            INSERT OR REPLACE INTO daily_reports
            (day, event_id, event_name, traffic_factor, revenue, cogs, rent, writeoffs, net_profit,
             sold_qty, missed_qty, rep_change, automation_actions_json, demand_factors_json, sales_json, cash_after)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            report["day"], report.get("event_id"), report.get("event_name"),
            report.get("traffic_factor"), report.get("revenue"), report.get("cogs"),
            report.get("rent"), report.get("writeoffs"), report.get("net_profit"),
            report.get("sold_qty"), report.get("missed_qty"), report.get("rep_change"),
            json.dumps(report.get("automation_actions", []), ensure_ascii=False),
            json.dumps(report.get("demand_factors", {}), ensure_ascii=False),
            json.dumps(report.get("sales", {}), ensure_ascii=False),
            report.get("cash_after"),
        ))
        conn.commit()


def get_daily_reports() -> List[Dict[str, Any]]:
    with get_conn() as conn:
        rows = conn.execute("SELECT * FROM daily_reports ORDER BY day").fetchall()
        result = []
        for r in rows:
            d = dict(r)
            d["automation_actions"] = json.loads(d.pop("automation_actions_json") or "[]")
            d["demand_factors"] = json.loads(d.pop("demand_factors_json") or "{}")
            d["sales"] = json.loads(d.pop("sales_json") or "{}")
            result.append(d)
        return result


def get_adaptation_weights() -> Dict[str, float]:
    init_db()
    with get_conn() as conn:
        rows = conn.execute("SELECT category, weight FROM adaptation_weights").fetchall()
        return {r["category"]: r["weight"] for r in rows}


def update_adaptation_weight(category: str, weight: float):
    with get_conn() as conn:
        conn.execute(
            "INSERT INTO adaptation_weights (category, weight) VALUES (?, ?) "
            "ON CONFLICT(category) DO UPDATE SET weight = excluded.weight, updated_at = CURRENT_TIMESTAMP",
            (category, round(weight, 4)),
        )
        conn.commit()


def add_adaptation_log(day: int, category: str, old_weight: float, new_weight: float, reason: str):
    with get_conn() as conn:
        conn.execute(
            "INSERT INTO adaptation_log (day, category, old_weight, new_weight, reason) VALUES (?, ?, ?, ?, ?)",
            (day, category, round(old_weight, 4), round(new_weight, 4), reason),
        )
        conn.commit()


def get_adaptation_log(limit: int = 50) -> List[Dict[str, Any]]:
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT * FROM adaptation_log ORDER BY id DESC LIMIT ?", (limit,)
        ).fetchall()
        return [dict(r) for r in rows]


def get_automation_rules() -> List[Dict[str, Any]]:
    with get_conn() as conn:
        rows = conn.execute("SELECT * FROM automation_rules ORDER BY id").fetchall()
        result = []
        for r in rows:
            d = dict(r)
            d["config"] = json.loads(d.pop("config_json"))
            d["enabled"] = bool(d["enabled"])
            result.append(d)
        return result


def save_automation_rule(product_id: str, rule_type: str, enabled: bool, config: Dict[str, Any]):
    with get_conn() as conn:
        conn.execute("""
            INSERT INTO automation_rules (product_id, rule_type, enabled, config_json)
            VALUES (?, ?, ?, ?)
            ON CONFLICT(product_id, rule_type) DO UPDATE SET
                enabled = excluded.enabled, config_json = excluded.config_json
        """, (product_id, rule_type, 1 if enabled else 0, json.dumps(config, ensure_ascii=False)))
        conn.commit()


def delete_automation_rule(product_id: str, rule_type: str):
    with get_conn() as conn:
        conn.execute(
            "DELETE FROM automation_rules WHERE product_id = ? AND rule_type = ?",
            (product_id, rule_type),
        )
        conn.commit()


def reset_game(seed: Optional[int] = None):
    init_db()
    with get_conn() as conn:
        conn.executescript("""
            DELETE FROM inventory;
            DELETE FROM orders;
            DELETE FROM daily_reports;
            DELETE FROM adaptation_log;
            DELETE FROM automation_rules;
            DELETE FROM operations;
            DELETE FROM product_prices;
            UPDATE adaptation_weights SET weight = 1.0, updated_at = CURRENT_TIMESTAMP;
        """)
        new_seed = seed if seed is not None else random.randint(1, 999999)
        conn.execute("""
            UPDATE game_state SET seed = ?, day = 1, cash = 100000, reputation = 50, level = 1,
                total_revenue = 0, total_profit = 0, player_money = 0, updated_at = CURRENT_TIMESTAMP
            WHERE id = 1
        """, (new_seed,))
        _seed_prices(conn)
        _seed_starter_inventory(conn)
        _seed_opening_operations(conn)
        conn.commit()


def get_total_inventory_qty() -> int:
    with get_conn() as conn:
        row = conn.execute("SELECT COALESCE(SUM(qty), 0) AS total FROM inventory").fetchone()
        return int(row["total"])


def get_incoming_qty() -> int:
    with get_conn() as conn:
        row = conn.execute(
            "SELECT COALESCE(SUM(json_extract(value, '$.qty')), 0) AS total "
            "FROM orders, json_each(items_json) WHERE status = 'in_transit'"
        ).fetchone()
        return int(row["total"] or 0)


def get_product_qty(product_id: str) -> int:
    with get_conn() as conn:
        row = conn.execute(
            "SELECT COALESCE(SUM(qty), 0) AS total FROM inventory WHERE product_id = ?",
            (product_id,),
        ).fetchone()
        return int(row["total"])


def get_incoming_product_qty(product_id: str) -> int:
    with get_conn() as conn:
        row = conn.execute(
            "SELECT COALESCE(SUM(json_extract(value, '$.qty')), 0) AS total "
            "FROM orders, json_each(items_json) "
            "WHERE status = 'in_transit' AND json_extract(value, '$.product_id') = ?",
            (product_id,),
        ).fetchone()
        return int(row["total"] or 0)
