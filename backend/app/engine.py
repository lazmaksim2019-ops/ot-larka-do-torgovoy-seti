"""Движок игры: спрос, продажи, репутация, адаптация, автоматизация, рекомендации.

Чистые функции спроса и репутации не ходят в БД и тестируются отдельно.
simulate_day собирает день целиком: прибытие заказов, автоматизация,
продажи FIFO, просрочка, аренда, репутация, адаптация, отчёт.
"""
import random
from dataclasses import dataclass
from typing import Any, Dict, List, Tuple

from .catalog import (
    CATEGORIES, PRODUCTS, get_event_for_day, get_level, get_product,
    get_supplier, get_weekday_factor, get_all_supplier_prices, stable_hash,
)
from .db import (
    add_adaptation_log, arrive_orders, consume_inventory, create_order,
    get_adaptation_weights, get_automation_rules, get_daily_reports,
    get_game_state, get_incoming_product_qty, get_incoming_qty, get_inventory,
    get_prices, get_product_qty, get_total_inventory_qty, record_operation, save_daily_report,
    set_price, update_adaptation_weight, update_game_state, writeoff_expired,
)

ADAPT_MIN, ADAPT_MAX = 0.6, 1.6


@dataclass
class SimulationResult:
    day: int
    event: Dict[str, Any]
    traffic_factor: float
    revenue: float
    cogs: float
    rent: float
    writeoffs: float
    net_profit: float
    sold_qty: int
    missed_qty: int
    rep_change: int
    automation_actions: List[Dict[str, Any]]
    demand_factors: Dict[str, float]
    sales: Dict[str, int]
    rent_paid: bool


def calculate_demand(product, level, seed: int, day: int, event: Dict[str, Any],
                     current_price: float, adaptation_weight: float,
                     reputation: int) -> Tuple[int, Dict[str, float]]:
    traffic_factor = level.base_traffic / 60.0
    weekday_factor = get_weekday_factor(day)
    event_traffic = event.get("traffic_mult", 1.0)
    event_mod = event.get("demand_mods", {}).get(product.category, 1.0)
    price_ratio = product.base_sell_price / max(current_price, 0.01)
    elasticity_factor = price_ratio ** product.elasticity
    rep_factor = 0.7 + (reputation / 100.0) * 0.6
    noise = random.Random(seed * 1000000 + day * 1000 + stable_hash(product.id)).uniform(0.85, 1.15)
    demand = (product.base_demand * traffic_factor * weekday_factor * event_traffic
              * event_mod * elasticity_factor * adaptation_weight * rep_factor * noise)
    factors = {
        "base_demand": product.base_demand,
        "traffic_factor": round(traffic_factor, 3),
        "weekday_factor": weekday_factor,
        "event_traffic_mult": event_traffic,
        "event_demand_mod": event_mod,
        "price_ratio": round(price_ratio, 3),
        "elasticity_factor": round(elasticity_factor, 3),
        "adaptation_weight": round(adaptation_weight, 3),
        "rep_factor": round(rep_factor, 3),
        "noise": round(noise, 3),
    }
    return max(0, int(round(demand))), factors


def calculate_reputation_change(state, sales, demand, missed, prices, inventory) -> int:
    change = 0
    empty_categories = {get_product(pid).category for pid, qty in missed.items() if qty > 0}
    change -= min(3, len(empty_categories))
    available = {get_product(i["product_id"]).category for i in inventory if i["qty"] > 0}
    if len(available) >= 5:
        change += 2
    elif len(available) >= 3:
        change += 1
    overpriced = sum(1 for pid, price in prices.items()
                     if price > get_product(pid).base_sell_price * 1.5)
    if prices and overpriced / len(prices) > 0.5:
        change -= 3
    elif overpriced == 0 and prices and available:
        change += 1
    change = max(-5, min(5, change))
    new_rep = max(0, min(100, state["reputation"] + change))
    return new_rep - state["reputation"]


def _stock_by_product(inventory) -> Dict[str, int]:
    stock = {p.id: 0 for p in PRODUCTS}
    for item in inventory:
        stock[item["product_id"]] = stock.get(item["product_id"], 0) + item["qty"]
    return stock


def run_autoorder(state, day: int) -> List[Dict[str, Any]]:
    """Автозаказ до продаж: уровень 2+, на уровнях 2-3 максимум 6 товаров."""
    if state["level"] < 2:
        return []
    level = get_level(state["level"])
    supplier_prices = get_all_supplier_prices(state["seed"], day)
    max_products = 6 if state["level"] < 4 else 999
    actions, done = [], 0
    cash = state["cash"]
    for rule in get_automation_rules():
        if done >= max_products:
            break
        if not rule["enabled"] or rule["rule_type"] != "autoorder":
            continue
        product_id, config = rule["product_id"], rule["config"]
        min_stock = int(config.get("min_stock", 0))
        target_stock = int(config.get("target_stock", 0))
        supplier_id = config.get("supplier_id", "distplus")
        available = get_product_qty(product_id) + get_incoming_product_qty(product_id)
        if available >= min_stock or target_stock <= available:
            continue
        supplier = get_supplier(supplier_id)
        buy_price = supplier_prices[supplier_id][product_id]
        needed = target_stock - available
        if needed * buy_price < supplier.min_order:
            needed = int(supplier.min_order / buy_price) + 1
        free_capacity = level.capacity - get_total_inventory_qty() - get_incoming_qty()
        needed = min(needed, free_capacity)
        if needed <= 0:
            continue
        cost = round(needed * buy_price, 2)
        if cost < supplier.min_order:
            actions.append({"type": "autoorder_skipped", "product_id": product_id,
                            "reason": "Недостаточно места на складе для минимальной партии поставщика",
                            "cost": cost})
            continue
        if cost > cash:
            actions.append({"type": "autoorder_skipped", "product_id": product_id,
                            "reason": "Не хватило кассы на автозаказ", "cost": cost})
            continue
        arrive_day = day + supplier.delivery_days
        create_order(supplier_id, [{"product_id": product_id, "qty": needed,
                                    "buy_price": buy_price}], day, arrive_day, cost)
        cash = round(cash - cost, 2)
        update_game_state(cash=cash)
        record_operation(day, "order_payment", level.name, product_id, needed, buy_price,
                         cost, -cost, 0,
                         f"Автозаказ: остаток ниже минимума {min_stock}, поставщик «{supplier.name}», прибытие в день {arrive_day}")
        state["cash"] = cash
        actions.append({"type": "autoorder", "product_id": product_id,
                        "product_name": get_product(product_id).name,
                        "supplier_id": supplier_id, "supplier_name": supplier.name,
                        "qty": needed, "cost": cost, "arrive_day": arrive_day})
        done += 1
    return actions


def run_autoprice(state, sales, missed, stock_before) -> List[Dict[str, Any]]:
    """Автопереоценка после продаж: уровень 3+."""
    if state["level"] < 3:
        return []
    prices = get_prices()
    inventory = get_inventory()
    actions = []
    for rule in get_automation_rules():
        if not rule["enabled"] or rule["rule_type"] != "autoprice":
            continue
        product_id = rule["product_id"]
        product = get_product(product_id)
        current_price = prices[product_id]
        batches = [i for i in inventory if i["product_id"] == product_id]
        qty_left = sum(i["qty"] for i in batches)
        avg_buy = (sum(i["qty"] * i["buy_price"] for i in batches) / qty_left
                   if qty_left else product.base_buy_price)
        config = rule.get("config") or {}
        min_price = round(avg_buy * float(config.get("min_price_mult", 1.05)), 2)
        max_price = round(product.base_sell_price * float(config.get("max_price_mult", 2.0)), 2)
        new_price, reason = current_price, ""
        if missed.get(product_id, 0) > 0 and qty_left == 0 and sales.get(product_id, 0) > 0:
            new_price = min(round(current_price * 1.05, 2), max_price)
            reason = "Товар распродался полностью, были упущенные продажи"
        elif stock_before.get(product_id, 0) > 0 and sales.get(product_id, 0) < stock_before[product_id] * 0.2 \
                and current_price > min_price:
            new_price = max(round(current_price * 0.95, 2), min_price)
            reason = "Товар уходит слабо, цена снижена"
        if new_price != current_price:
            set_price(product_id, new_price)
            actions.append({"type": "autoprice", "product_id": product_id,
                            "product_name": product.name,
                            "old_price": current_price, "new_price": new_price,
                            "reason": reason})
    return actions


def _adapt_categories(day, weights, sales, missed, stock_before, prices):
    for category in CATEGORIES:
        products = [p for p in PRODUCTS if p.category == category]
        cat_stock = sum(stock_before.get(p.id, 0) for p in products)
        cat_sold = sum(sales.get(p.id, 0) for p in products)
        cat_missed = sum(missed.get(p.id, 0) for p in products)
        if cat_stock <= 0:
            continue
        sell_through = cat_sold / cat_stock
        old = weights.get(category, 1.0)
        new, reason = old, ""
        if cat_missed > 0 and sell_through > 0.8:
            new = min(ADAPT_MAX, old + 0.04)
            reason = "Распродано больше 80% остатка и были упущенные продажи: покупатели привыкают ходить за этим сюда"
        elif sell_through < 0.25 and any(prices[p.id] > p.base_sell_price for p in products):
            new = max(ADAPT_MIN, old - 0.03)
            reason = "Распродано меньше 25% остатка при ценах выше базовых: интерес к категории падает"
        elif 0.4 <= sell_through <= 0.8 and old != 1.0:
            new = max(1.0, old - 0.01) if old > 1.0 else min(1.0, old + 0.01)
            reason = "Продажи в норме, вес медленно возвращается к 1.0"
        new = round(new, 4)
        if new != round(old, 4):
            update_adaptation_weight(category, new)
            add_adaptation_log(day, category, old, new, reason)


def simulate_day(seed: int, day: int) -> SimulationResult:
    state = get_game_state()
    level = get_level(state["level"])
    weights = get_adaptation_weights()
    prices = get_prices()
    event = get_event_for_day(seed, day)

    actions: List[Dict[str, Any]] = []
    actions.extend(run_autoorder(state, day))
    state = get_game_state()

    inventory = get_inventory()
    stock_before = _stock_by_product(inventory)
    demand, sales, missed = {}, {}, {}
    elasticity_factors = []
    revenue = cogs = 0.0
    for product in PRODUCTS:
        d, factors = calculate_demand(product, level, seed, day, event, prices[product.id],
                                      weights.get(product.category, 1.0), state["reputation"])
        demand[product.id] = d
        elasticity_factors.append(factors["elasticity_factor"])
        sold = min(d, stock_before[product.id])
        sales[product.id] = sold
        missed[product.id] = max(0, d - stock_before[product.id])
        if sold > 0:
            cogs += consume_inventory(product.id, sold)
            revenue += sold * prices[product.id]
            record_operation(day, "sale", level.name, product.id, sold, prices[product.id],
                             round(sold * prices[product.id], 2),
                             round(sold * prices[product.id], 2), -sold,
                             f"Продажи за день {day}, спрос был {d} шт")
    revenue, cogs = round(revenue, 2), round(cogs, 2)

    writeoff = writeoff_expired(day)
    for pid, qty in writeoff["by_product"].items():
        cost = writeoff["by_product_cost"].get(pid, 0)
        record_operation(day, "writeoff", level.name, pid, qty,
                         round(cost / qty, 2) if qty else 0, cost, 0, -qty,
                         "Списание просроченной партии по себестоимости")
    # Заказы со сроком прибытия завтра утром уже на полках к началу нового дня
    for arrived in arrive_orders(day + 1):
        for item in arrived["items"]:
            record_operation(day + 1, "delivery", level.name, item["product_id"], item["qty"],
                             item["buy_price"], round(item["qty"] * item["buy_price"], 2),
                             0, item["qty"],
                             f"Поставка по заказу №{arrived['id']} прибыла на склад")
        actions.append({"type": "arrival", "order_id": arrived["id"],
                        "supplier_id": arrived["supplier_id"], "items": arrived["items"]})
    rent = level.rent
    rent_paid = state["cash"] + revenue >= rent
    new_cash = round(state["cash"] + revenue - rent, 2) if rent_paid else 0.0
    net_profit = round(revenue - cogs - rent - writeoff["cost"], 2)
    rent_cash_delta = -rent if rent_paid else -round(state["cash"] + revenue, 2)
    record_operation(day, "rent", level.name, None, 0, 0, rent, rent_cash_delta, 0,
                     f"Аренда за день {day}" + ("" if rent_paid else ", денег не хватило, касса обнулилась"))

    actions.extend(run_autoprice(state, sales, missed, stock_before))

    rep_change = calculate_reputation_change(state, sales, demand, missed, prices, inventory)
    if not rent_paid:
        rep_change = max(-5, rep_change - 5)
    new_rep = max(0, min(100, state["reputation"] + rep_change))
    rep_change = new_rep - state["reputation"]

    _adapt_categories(day, weights, sales, missed, stock_before, prices)

    update_game_state(day=day + 1, cash=new_cash, reputation=new_rep,
                      total_revenue=round(state["total_revenue"] + revenue, 2),
                      total_profit=round(state["total_profit"] + net_profit, 2))

    demand_factors = {
        "weekday": get_weekday_factor(day),
        "event": event.get("traffic_mult", 1.0),
        "price": round(sum(elasticity_factors) / len(elasticity_factors), 3),
        "reputation": round(0.7 + (state["reputation"] / 100.0) * 0.6, 3),
        "adaptation": round(sum(weights.values()) / len(weights), 3) if weights else 1.0,
    }
    result = SimulationResult(
        day=day, event=event,
        traffic_factor=round(level.base_traffic / 60.0 * get_weekday_factor(day)
                             * event.get("traffic_mult", 1.0), 3),
        revenue=revenue, cogs=cogs, rent=rent, writeoffs=writeoff["cost"],
        net_profit=net_profit, sold_qty=sum(sales.values()),
        missed_qty=sum(missed.values()), rep_change=rep_change,
        automation_actions=actions, demand_factors=demand_factors,
        sales=sales, rent_paid=rent_paid,
    )
    save_daily_report({
        "day": day, "event_id": event["id"], "event_name": event["name"],
        "traffic_factor": result.traffic_factor, "revenue": revenue, "cogs": cogs,
        "rent": rent, "writeoffs": writeoff["cost"], "net_profit": net_profit,
        "sold_qty": result.sold_qty, "missed_qty": result.missed_qty,
        "rep_change": rep_change, "automation_actions": actions,
        "demand_factors": demand_factors, "sales": sales, "cash_after": new_cash,
    })
    return result


def get_recommendations() -> List[Dict[str, Any]]:
    state = get_game_state()
    inventory = get_inventory()
    prices = get_prices()
    reports = get_daily_reports()
    last_sales = reports[-1]["sales"] if reports else {}
    stock = _stock_by_product(inventory)
    recommendations = []

    can, _ = can_upgrade_level()
    if can:
        next_level = get_level(state["level"] + 1)
        recommendations.append({
            "type": "upgrade", "priority": 0,
            "title": f"Можно переходить на уровень «{next_level.name}»",
            "text": f"Касса {state['cash']:,.0f} ₽ и суммарная выручка {state['total_revenue']:,.0f} ₽ закрывают условия перехода.".replace(",", " "),
            "action": {"type": "upgrade"},
        })

    for product in PRODUCTS:
        qty = stock[product.id]
        daily = last_sales.get(product.id, 0)
        batches = [i for i in inventory if i["product_id"] == product.id]
        if qty == 0:
            recommendations.append({
                "type": "out_of_stock", "priority": 1,
                "title": f"{product.name}: нет в наличии",
                "text": "Пустая полка теряет продажи и репутацию. Закажите товар у поставщика.",
                "action": {"type": "order", "product_id": product.id},
            })
            continue
        if daily > 0 and qty < daily * 2:
            recommendations.append({
                "type": "stock_low", "priority": 1,
                "title": f"{product.name} заканчивается",
                "text": f"Остаток {qty} шт, вчера продано {daily} шт. Хватит примерно на {qty / daily:.1f} дн.",
                "action": {"type": "order", "product_id": product.id},
            })
        nearest = min(i["expiry_day"] for i in batches)
        days_left = nearest - state["day"]
        expiring_qty = sum(i["qty"] for i in batches if i["expiry_day"] == nearest)
        if days_left <= 2:
            recommendations.append({
                "type": "expiring", "priority": 2,
                "title": f"{product.name}: партия истекает через {max(days_left, 0)} дн",
                "text": f"{expiring_qty} шт нужно продать до конца срока. Снижение цены на 20% ускорит продажу.",
                "action": {"type": "price", "product_id": product.id,
                           "suggest": round(prices[product.id] * 0.8, 2)},
            })
        avg_buy = sum(i["qty"] * i["buy_price"] for i in batches) / qty
        if prices[product.id] < avg_buy * 1.1:
            recommendations.append({
                "type": "low_margin", "priority": 3,
                "title": f"Малая наценка: {product.name}",
                "text": f"Цена {prices[product.id]:.0f} ₽ при закупке {avg_buy:.0f} ₽, наценка меньше 10%.",
                "action": {"type": "price", "product_id": product.id,
                           "suggest": round(avg_buy * 1.35, 2)},
            })
        if daily > 0 and qty > daily * 14:
            recommendations.append({
                "type": "dead_stock", "priority": 4,
                "title": f"Мёртвый запас: {product.name}",
                "text": f"Остатка {qty} шт хватит на {qty // daily} дней продаж. Деньги заморожены в товаре.",
                "action": {"type": "price", "product_id": product.id,
                           "suggest": round(prices[product.id] * 0.9, 2)},
            })

    empty = sum(1 for qty in stock.values() if qty == 0)
    if empty and state["cash"] > 20000:
        recommendations.append({
            "type": "idle_cash", "priority": 5,
            "title": "Касса простаивает при пустых полках",
            "text": f"Отсутствует товаров: {empty}, в кассе {state['cash']:,.0f} ₽. Закупка вернётся выручкой.".replace(",", " "),
            "action": {"type": "orders_page"},
        })
    recommendations.sort(key=lambda r: r["priority"])
    return recommendations[:10]


def can_upgrade_level() -> Tuple[bool, str]:
    state = get_game_state()
    if state["level"] >= 4:
        return False, "Достигнут максимальный уровень «Торговая сеть»"
    next_level = get_level(state["level"] + 1)
    if state["cash"] < next_level.upgrade_cost:
        return False, (f"Для уровня «{next_level.name}» нужно {next_level.upgrade_cost:,.0f} ₽ в кассе, "
                       f"сейчас {state['cash']:,.0f} ₽").replace(",", " ")
    if state["total_revenue"] < next_level.revenue_threshold:
        return False, (f"Для уровня «{next_level.name}» нужна суммарная выручка "
                       f"{next_level.revenue_threshold:,.0f} ₽, сейчас {state['total_revenue']:,.0f} ₽").replace(",", " ")
    return True, "Условия перехода выполнены"


def upgrade_level() -> bool:
    can, _ = can_upgrade_level()
    if not can:
        return False
    state = get_game_state()
    next_level = get_level(state["level"] + 1)
    update_game_state(cash=round(state["cash"] - next_level.upgrade_cost, 2),
                      level=state["level"] + 1)
    record_operation(state["day"], "upgrade", next_level.name, None, 0, 0,
                     next_level.upgrade_cost, -next_level.upgrade_cost, 0,
                     f"Расширение бизнеса: переход на уровень «{next_level.name}»")
    return True


def reset_adaptation() -> None:
    state = get_game_state()
    old_weights = get_adaptation_weights()
    for category in CATEGORIES:
        old = old_weights.get(category, 1.0)
        update_adaptation_weight(category, 1.0)
        if old != 1.0:
            add_adaptation_log(state["day"], category, old, 1.0,
                               "Ручной сброс пользователем")
