import os
import json
import re
import uuid
from typing import Dict, Any, List, Optional
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel, Field

from .db import (
    init_db, get_game_state, get_inventory, get_orders, get_prices, set_price,
    get_daily_reports, get_adaptation_weights, get_adaptation_log,
    get_automation_rules, get_total_inventory_qty, get_incoming_qty,
    get_product_qty, get_incoming_product_qty, create_order, cancel_order,
    update_game_state, reset_game, save_automation_rule, delete_automation_rule,
    record_operation, get_operations, reconciliation,
    set_session_db_path, reset_session_db_path, get_db_path
)
from .engine import (
    simulate_day, get_recommendations, can_upgrade_level, upgrade_level, reset_adaptation
)
from .catalog import (
    PRODUCTS, SUPPLIERS, LEVELS, CATEGORIES, get_product, get_supplier, get_level,
    get_categories, get_day_name, get_all_supplier_prices
)

from contextlib import asynccontextmanager

@asynccontextmanager
async def lifespan(app):
    init_db()
    yield

app = FastAPI(title="От ларька до торговой сети", lifespan=lifespan)

SESSION_COOKIE = "laryok_session"
_SESSION_RE = re.compile(r"^[0-9a-f]{32}$")


@app.middleware("http")
async def session_game(request: Request, call_next):
    """У каждого посетителя своя игра: отдельная база по cookie сессии.

    Проверяющий, владелец и любой гость не видят чужой прогресс, каждый
    начинает с ларька дня 1, а его игра сохраняется на сервере и
    переживает перезапуск и перезагрузку страницы.
    """
    session_id = request.cookies.get(SESSION_COOKIE, "")
    is_new = not _SESSION_RE.match(session_id or "")
    if is_new:
        session_id = uuid.uuid4().hex
    base = Path(os.environ.get("GAME_DB", str(BASE_DIR / "data" / "game.db")))
    db_path = base.parent / "sessions" / f"{session_id}.db"
    token = set_session_db_path(str(db_path))
    try:
        if not db_path.exists():
            init_db()
        response = await call_next(request)
    finally:
        reset_session_db_path(token)
    if is_new:
        response.set_cookie(SESSION_COOKIE, session_id, max_age=60 * 60 * 24 * 180,
                            httponly=True, samesite="lax")
    return response

BASE_DIR = Path(__file__).resolve().parent.parent.parent
FRONTEND_DIR = BASE_DIR / "frontend"

app.mount("/static", StaticFiles(directory=str(FRONTEND_DIR)), name="static")

class OrderItem(BaseModel):
    product_id: str
    qty: int = Field(gt=0)

class CreateOrderRequest(BaseModel):
    supplier_id: str
    items: List[OrderItem]

class PriceUpdateRequest(BaseModel):
    product_id: str
    price: float = Field(gt=0)

class AutomationRuleRequest(BaseModel):
    product_id: str
    rule_type: str
    enabled: bool
    config: Dict[str, Any]

class ResetGameRequest(BaseModel):
    seed: Optional[int] = None

class WithdrawRequest(BaseModel):
    amount: float = Field(gt=0)

class BulkAdvanceRequest(BaseModel):
    days: int = Field(ge=1, le=30)

def get_state_response() -> Dict[str, Any]:
    state = get_game_state()
    level = get_level(state["level"])
    inventory = get_inventory()
    orders = get_orders()
    reports = get_daily_reports()
    weights = get_adaptation_weights()
    adaptation_log = get_adaptation_log(20)
    automation_rules = get_automation_rules()
    recommendations = get_recommendations()
    supplier_prices = get_all_supplier_prices(state["seed"], state["day"])
    prices = get_prices()
    
    products_data = []
    total_qty = get_total_inventory_qty()
    incoming_qty = get_incoming_qty()
    
    for product in PRODUCTS:
        inv_items = [i for i in inventory if i["product_id"] == product.id]
        total_product_qty = sum(i["qty"] for i in inv_items)
        nearest_expiry = min((i["expiry_day"] for i in inv_items), default=None)
        avg_buy_price = sum(i["qty"] * i["buy_price"] for i in inv_items) / max(total_product_qty, 1) if total_product_qty > 0 else product.base_buy_price
        
        sell_price = prices.get(product.id, product.base_sell_price)
        
        last_sales = reports[-1].get("sales", {}) if reports else {}
        yesterday_sales = last_sales.get(product.id, 0)
        
        days_of_stock = total_product_qty / max(yesterday_sales, 1) if yesterday_sales > 0 else None
        
        warnings = []
        if total_product_qty == 0:
            warnings.append("Нет в наличии")
        elif days_of_stock is not None and days_of_stock < 2:
            warnings.append(f"Закончится через {days_of_stock:.1f} дн")
        if nearest_expiry is not None:
            days_left = nearest_expiry - state["day"]
            if days_left <= 2 and days_left >= 0:
                warnings.append(f"Просрочка через {days_left} дн")
            elif days_left < 0:
                warnings.append("Просрочено!")
        
        products_data.append({
            "id": product.id,
            "name": product.name,
            "category": product.category,
            "qty": total_product_qty,
            "nearest_expiry": nearest_expiry,
            "avg_buy_price": round(avg_buy_price, 2),
            "sell_price": round(sell_price, 2),
            "markup_pct": round((sell_price / avg_buy_price - 1) * 100, 1) if avg_buy_price > 0 else 0,
            "yesterday_sales": yesterday_sales,
            "days_of_stock": round(days_of_stock, 1) if days_of_stock else None,
            "warnings": warnings,
            "base_sell_price": product.base_sell_price,
            "base_demand": product.base_demand,
            "base_buy_price": product.base_buy_price,
            "shelf_life": product.shelf_life,
            "incoming_qty": get_incoming_product_qty(product.id),
        })
    
    suppliers_data = []
    for supplier in SUPPLIERS:
        prices = supplier_prices.get(supplier.id, {})
        suppliers_data.append({
            "id": supplier.id,
            "name": supplier.name,
            "price_mult": supplier.price_multiplier,
            "delivery_days": supplier.delivery_days,
            "lead_days": supplier.delivery_days,
            "min_order": supplier.min_order,
            "discount_threshold": supplier.discount_threshold,
            "discount_percent": supplier.discount_percent,
            "prices": {pid: round(p, 2) for pid, p in prices.items()},
        })
    
    levels_data = []
    for lvl in LEVELS:
        can_upg, reason = (True, "") if lvl.id == state["level"] else (False, "")
        if lvl.id == state["level"] + 1:
            can_upg, reason = can_upgrade_level()
        levels_data.append({
            "id": lvl.id,
            "name": lvl.name,
            "capacity": lvl.capacity,
            "rent": lvl.rent,
            "base_traffic": lvl.base_traffic,
            "upgrade_cost": lvl.upgrade_cost,
            "revenue_threshold": lvl.revenue_threshold,
            "is_current": lvl.id == state["level"],
            "can_upgrade": can_upg,
            "upgrade_reason": reason,
        })
    
    automation_rules_data = []
    for rule in automation_rules:
        p = get_product(rule["product_id"])
        automation_rules_data.append({
            "product_id": rule["product_id"],
            "product_name": p.name,
            "rule_type": rule["rule_type"],
            "enabled": bool(rule["enabled"]),
            "config": rule["config"],
        })
    
    total_capacity = level.capacity
    used_capacity = total_qty + incoming_qty
    
    return {
        "seed": state["seed"],
        "day": state["day"],
        "day_name": get_day_name(state["day"]),
        "cash": round(state["cash"], 2),
        "reputation": state["reputation"],
        "level": state["level"],
        "level_name": level.name,
        "total_revenue": round(state["total_revenue"], 2),
        "total_profit": round(state["total_profit"], 2),
        "player_money": round(state.get("player_money", 0), 2),
        "withdraw_available": round(max(0.0, min(state["cash"],
            state["total_profit"] - state.get("player_money", 0))), 2),
        "reconciliation": reconciliation(),
        "products": products_data,
        "suppliers": suppliers_data,
        "levels": levels_data,
        "orders": orders,
        "categories": CATEGORIES,
        "adaptation_weights": weights,
        "adaptation_log": adaptation_log,
        "automation_rules": automation_rules_data,
        "recommendations": recommendations,
        "reports": reports,
        "capacity_used": used_capacity,
        "capacity_total": total_capacity,
        "automation_unlocked": {
            "autoorder": state["level"] >= 2,
            "autoprice": state["level"] >= 3,
            "unlimited": state["level"] >= 4,
        },
    }

@app.get("/api/state")
def api_state():
    return get_state_response()

@app.post("/api/orders")
def api_create_order(req: CreateOrderRequest):
    state = get_game_state()
    level = get_level(state["level"])
    try:
        supplier = get_supplier(req.supplier_id)
    except KeyError:
        raise HTTPException(400, "Неизвестный поставщик")
    if not req.items:
        raise HTTPException(400, "Заказ пустой: добавьте товары")
    supplier_prices = get_all_supplier_prices(state["seed"], state["day"])[req.supplier_id]

    merged: Dict[str, int] = {}
    for item in req.items:
        try:
            get_product(item.product_id)
        except KeyError:
            raise HTTPException(400, f"Неизвестный товар: {item.product_id}")
        merged[item.product_id] = merged.get(item.product_id, 0) + item.qty

    order_items = []
    subtotal = 0.0
    for product_id, qty in merged.items():
        buy_price = supplier_prices[product_id]
        order_items.append({"product_id": product_id, "qty": qty, "buy_price": buy_price})
        subtotal += buy_price * qty
    discount = 0.0
    if supplier.discount_threshold and subtotal >= supplier.discount_threshold:
        for item in order_items:
            item["buy_price"] = round(item["buy_price"] * (1 - supplier.discount_percent), 2)
        # Итог из округлённых цен позиций: журнал сходится с кассой до копейки
        total_cost = round(sum(i["qty"] * i["buy_price"] for i in order_items), 2)
        discount = round(subtotal - total_cost, 2)
    else:
        total_cost = round(subtotal, 2)

    if total_cost < supplier.min_order:
        raise HTTPException(400, f"Сумма заказа {total_cost:,.0f} ₽ меньше минимальной {supplier.min_order:,.0f} ₽ для поставщика «{supplier.name}»".replace(",", " "))
    if total_cost > state["cash"]:
        raise HTTPException(400, f"Недостаточно средств: нужно {total_cost:,.0f} ₽, в кассе {state['cash']:,.0f} ₽".replace(",", " "))
    order_qty = sum(merged.values())
    used = get_total_inventory_qty() + get_incoming_qty()
    if used + order_qty > level.capacity:
        raise HTTPException(400, f"Не хватает места на складе: занято и едет {used} шт, заказ {order_qty} шт, вместимость уровня «{level.name}» {level.capacity} шт")

    arrive_day = state["day"] + supplier.delivery_days
    order_id = create_order(req.supplier_id, order_items, state["day"], arrive_day, total_cost)
    update_game_state(cash=round(state["cash"] - total_cost, 2))
    for item in order_items:
        amount = round(item["qty"] * item["buy_price"], 2)
        record_operation(state["day"], "order_payment", level.name, item["product_id"],
                         item["qty"], item["buy_price"], amount, -amount, 0,
                         f"Заказ №{order_id} у поставщика «{supplier.name}», оплата сразу, прибытие в день {arrive_day}")
    return {"id": order_id, "arrive_day": arrive_day, "total_cost": total_cost,
            "discount": discount, "status": "in_transit"}

class ReorderRequest(BaseModel):
    supplier_id: Optional[str] = None


def _needed_items():
    """Что закончилось или заканчивается и сколько дозаказать.

    Количество по каждой позиции: запас примерно на 5 дней продаж минус
    остаток и уже едущие заказы.
    """
    state = get_state_response()
    level_info = get_level(state["level"])
    needed = []
    for product in state["products"]:
        catalog_product = get_product(product["id"])
        expected_daily = max(1, round(catalog_product.base_demand * level_info.base_traffic / 60))
        daily = min(product["yesterday_sales"] or expected_daily, round(expected_daily * 1.5))
        effective = product["qty"] + (product["incoming_qty"] or 0)
        if effective >= daily * 2:
            continue
        target = daily * 3
        qty = target - effective
        if qty > 0:
            needed.append({"product_id": product["id"], "name": product["name"], "qty": qty})
    # Не предлагать больше, чем влезает на склад с учётом едущих заказов
    level = get_level(state["level"])
    free = level.capacity - state["capacity_used"]
    total_qty = sum(i["qty"] for i in needed)
    if total_qty > free > 0:
        scale = free / total_qty
        for item in needed:
            item["qty"] = max(1, int(item["qty"] * scale))
    elif free <= 0:
        needed = []
    return state, needed


@app.get("/api/orders/reorder-preview")
def api_reorder_preview():
    """Предпросмотр заказа недостающего: позиции и цена у каждого поставщика."""
    state, needed = _needed_items()
    suppliers = []
    for supplier in state["suppliers"]:
        total = round(sum(supplier["prices"][i["product_id"]] * i["qty"] for i in needed), 2)
        if supplier["discount_threshold"] and total >= supplier["discount_threshold"]:
            total = round(total * (1 - supplier["discount_percent"]), 2)
        suppliers.append({
            "id": supplier["id"], "name": supplier["name"],
            "delivery_days": supplier["delivery_days"], "min_order": supplier["min_order"],
            "total": total, "arrive_day": state["day"] + supplier["delivery_days"],
            "affordable": total <= state["cash"],
        })
    return {"items": needed, "suppliers": suppliers, "cash": state["cash"]}


@app.post("/api/orders/reorder-needed")
def api_reorder_needed(req: Optional[ReorderRequest] = None):
    """Заказать всё недостающее. Поставщика выбирает игрок; без выбора
    система берёт быстрого, а если он не проходит, остальных по очереди.
    Если сумма ниже минимума поставщика, количества увеличиваются."""
    state, needed = _needed_items()
    if not needed:
        raise HTTPException(400, "Сейчас ничего дозаказывать не нужно: все товары в наличии с запасом")
    chosen = req.supplier_id if req else None
    order = (chosen,) if chosen else ("distplus", "freshprod", "optibase")
    last_error = None
    for supplier_id in order:
        supplier = get_supplier(supplier_id)
        items = [dict(item) for item in needed]
        for _ in range(6):
            try:
                result = api_create_order(CreateOrderRequest(
                    supplier_id=supplier_id,
                    items=[OrderItem(product_id=i["product_id"], qty=i["qty"]) for i in items]))
                result["supplier_name"] = supplier.name
                result["items"] = items
                result["new_state"] = get_state_response()
                return result
            except HTTPException as exc:
                last_error = exc
                if "минимальной" in str(exc.detail):
                    for item in items:
                        item["qty"] = int(item["qty"] * 1.5) + 5
                    continue
                break
    raise last_error or HTTPException(400, "Не удалось оформить заказ недостающего")

@app.post("/api/orders/{order_id}/cancel")
def api_cancel_order(order_id: int):
    state = get_game_state()
    orders = get_orders()
    order = next((o for o in orders if o["id"] == order_id), None)
    
    if not order:
        raise HTTPException(400, "Заказ не найден или уже не в пути")
    
    if cancel_order(order_id):
        update_game_state(cash=round(state["cash"] + order["total_cost"], 2))
        record_operation(state["day"], "order_refund", get_level(state["level"]).name, None,
                         0, 0, order["total_cost"], order["total_cost"], 0,
                         f"Отмена заказа №{order_id}, деньги возвращены в кассу")
        return {"status": "cancelled", "refunded": order["total_cost"]}
    
    raise HTTPException(400, "Не удалось отменить заказ")

@app.post("/api/prices")
def api_update_price(req: PriceUpdateRequest):
    try:
        product = get_product(req.product_id)
    except KeyError:
        raise HTTPException(400, "Неизвестный товар")
    max_price = product.base_sell_price * 10
    if req.price > max_price:
        raise HTTPException(400, f"Цена выше разумного предела {max_price:,.0f} ₽ (в 10 раз выше базовой)".replace(",", " "))
    set_price(req.product_id, req.price)
    return {"status": "updated", "product_id": req.product_id, "price": round(req.price, 2)}

@app.post("/api/day/advance")
def api_advance_day():
    state = get_game_state()
    report = simulate_day(state["seed"], state["day"])
    return {
        "day": report.day,
        "event": report.event,
        "traffic_factor": round(report.traffic_factor, 3),
        "revenue": report.revenue,
        "cogs": report.cogs,
        "rent": report.rent,
        "writeoffs": report.writeoffs,
        "net_profit": report.net_profit,
        "sold_qty": report.sold_qty,
        "missed_qty": report.missed_qty,
        "rep_change": report.rep_change,
        "rent_paid": report.rent_paid,
        "automation_actions": report.automation_actions,
        "demand_factors": report.demand_factors,
        "sales": report.sales,
        "new_state": get_state_response(),
    }

@app.get("/api/operations")
def api_operations(search: str = "", type: str = "", product_id: str = "",
                   store: str = "", limit: int = 50, offset: int = 0):
    limit = max(1, min(limit, 200))
    offset = max(0, offset)
    result = get_operations(search=search, type_=type, product_id=product_id,
                            store=store, limit=limit, offset=offset)
    result["reconciliation"] = reconciliation()
    return result

@app.post("/api/withdraw")
def api_withdraw(req: WithdrawRequest):
    state = get_game_state()
    player_money = state.get("player_money", 0)
    earned_available = round(state["total_profit"] - player_money, 2)
    if req.amount > earned_available:
        raise HTTPException(400,
            f"Забрать можно только заработанное: чистая прибыль за всё время {state['total_profit']:,.0f} ₽, "
            f"уже забрано {player_money:,.0f} ₽, доступно {max(earned_available, 0):,.0f} ₽. "
            "Стартовый капитал и деньги в товаре не забираются.".replace(",", " "))
    if req.amount > state["cash"]:
        raise HTTPException(400,
            f"В кассе магазина сейчас {state['cash']:,.0f} ₽, остальная прибыль вложена в товар на складе. "
            "Продайте товар или заберите меньшую сумму.".replace(",", " "))
    amount = round(req.amount, 2)
    update_game_state(cash=round(state["cash"] - amount, 2),
                      player_money=round(player_money + amount, 2))
    record_operation(state["day"], "withdraw", get_level(state["level"]).name, None,
                     0, 0, amount, -amount, 0,
                     "Игрок забрал часть заработанной прибыли себе, деньги магазина и игрока учитываются отдельно")
    return {"status": "withdrawn", "amount": amount, "new_state": get_state_response()}

@app.post("/api/day/advance-bulk")
def api_advance_bulk(req: BulkAdvanceRequest):
    summaries = []
    for _ in range(req.days):
        state = get_game_state()
        report = simulate_day(state["seed"], state["day"])
        summaries.append({
            "day": report.day, "event": report.event["name"],
            "revenue": report.revenue, "net_profit": report.net_profit,
            "sold_qty": report.sold_qty, "missed_qty": report.missed_qty,
        })
    return {"days": summaries, "new_state": get_state_response()}

@app.post("/api/level/upgrade")
def api_upgrade_level():
    can, reason = can_upgrade_level()
    if not can:
        raise HTTPException(400, reason)
    
    success = upgrade_level()
    if not success:
        raise HTTPException(400, "Не удалось перейти на следующий уровень")
    
    return {"status": "upgraded", "new_state": get_state_response()}

@app.post("/api/automation")
def api_save_automation(req: AutomationRuleRequest):
    state = get_game_state()
    try:
        get_product(req.product_id)
    except KeyError:
        raise HTTPException(400, "Неизвестный товар")
    if req.rule_type not in ("autoorder", "autoprice"):
        raise HTTPException(400, "Неизвестный тип правила автоматизации")
    if req.enabled and req.rule_type == "autoorder" and state["level"] < 2:
        raise HTTPException(400, "Автозаказ открывается на уровне «Магазин»")
    if req.enabled and req.rule_type == "autoprice" and state["level"] < 3:
        raise HTTPException(400, "Автопереоценка открывается на уровне «Супермаркет»")
    if req.enabled and req.rule_type == "autoorder" and state["level"] < 4:
        active = [r for r in get_automation_rules()
                  if r["enabled"] and r["rule_type"] == "autoorder"
                  and r["product_id"] != req.product_id]
        if len(active) >= 6:
            raise HTTPException(400, "На этом уровне автозаказ работает максимум по 6 товарам, без лимита на уровне «Торговая сеть»")
    if req.enabled:
        save_automation_rule(req.product_id, req.rule_type, True, req.config)
    else:
        delete_automation_rule(req.product_id, req.rule_type)
    return {"status": "saved"}

@app.post("/api/adaptation/reset")
def api_reset_adaptation():
    reset_adaptation()
    return {"status": "reset", "weights": get_adaptation_weights()}

@app.post("/api/game/reset")
def api_reset_game(req: ResetGameRequest):
    reset_game(req.seed)
    return {"status": "reset", "new_state": get_state_response()}

@app.get("/")
def root():
    return FileResponse(str(FRONTEND_DIR / "index.html"))

@app.get("/health")
def health():
    return {"status": "ok"}

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)