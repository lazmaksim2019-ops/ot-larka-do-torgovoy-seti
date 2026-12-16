import os
import tempfile

import pytest

os.environ["GAME_DB"] = os.path.join(tempfile.gettempdir(), "test_game_engine.db")

from backend.app import catalog, db, engine


@pytest.fixture(autouse=True)
def fresh_db():
    if os.path.exists(os.environ["GAME_DB"]):
        os.remove(os.environ["GAME_DB"])
    db.init_db()
    # для юнит-тестов склада начинаем с пустых полок
    with db.get_conn() as conn:
        conn.execute("DELETE FROM inventory")
        conn.commit()
    yield


def demand_at(price, day=1, weight=1.0, reputation=50):
    product = catalog.get_product("bread")
    level = catalog.get_level(1)
    event = catalog.get_event_for_day(42, day)
    return engine.calculate_demand(product, level, 42, day, event, price, weight, reputation)[0]


def test_demand_falls_when_price_rises():
    assert demand_at(100.0) < demand_at(50.0)


def test_demand_rises_with_adaptation_weight():
    assert demand_at(55.0, weight=1.4) > demand_at(55.0, weight=0.7)


def test_demand_deterministic():
    assert len({demand_at(55.0) for _ in range(5)}) == 1


def test_fifo_consumption():
    db.add_inventory("bread", 10, 35.0, 5)
    db.add_inventory("bread", 5, 36.0, 6)
    cost = db.consume_inventory("bread", 8)
    assert abs(cost - 8 * 35.0) < 0.01
    assert db.get_product_qty("bread") == 7
    cost = db.consume_inventory("bread", 4)
    assert abs(cost - (2 * 35.0 + 2 * 36.0)) < 0.01


def test_writeoff_expired_only():
    db.add_inventory("milk", 10, 55.0, 3)
    db.add_inventory("bread", 5, 35.0, 10)
    result = db.writeoff_expired(5)
    assert result["qty"] == 10
    assert abs(result["cost"] - 550.0) < 0.01
    assert db.get_product_qty("milk") == 0
    assert db.get_product_qty("bread") == 5


def test_adaptation_bounds_and_logging():
    db.reset_game()
    for _ in range(30):
        engine._adapt_categories(
            day=1,
            weights=db.get_adaptation_weights(),
            sales={p.id: 100 for p in catalog.PRODUCTS},
            missed={p.id: 10 for p in catalog.PRODUCTS},
            stock_before={p.id: 100 for p in catalog.PRODUCTS},
            prices={p.id: p.base_sell_price for p in catalog.PRODUCTS},
        )
    weights = db.get_adaptation_weights()
    assert all(0.6 <= w <= 1.6 for w in weights.values())
    assert weights["Свежие"] == pytest.approx(1.6)
    log = db.get_adaptation_log(50)
    assert log and all(entry["reason"] for entry in log)


def test_adaptation_reset():
    db.update_adaptation_weight("Напитки", 0.7)
    engine.reset_adaptation()
    assert all(w == 1.0 for w in db.get_adaptation_weights().values())


def test_reputation_bounds():
    state = {"reputation": 98}
    change = engine.calculate_reputation_change(
        state, {"bread": 10}, {"bread": 10}, {"bread": 0},
        {"bread": 55}, [{"product_id": "bread", "qty": 5}])
    assert state["reputation"] + change <= 100
    assert -5 <= change <= 5
    state = {"reputation": 2}
    change = engine.calculate_reputation_change(
        state, {}, {"bread": 10}, {"bread": 10},
        {"bread": 200}, [])
    assert state["reputation"] + change >= 0


def test_reputation_falls_on_empty_shelves():
    change = engine.calculate_reputation_change(
        {"reputation": 50}, {"bread": 0}, {"bread": 10}, {"bread": 10},
        {"bread": 55}, [])
    assert change < 0


def test_simulate_day_balances_and_persists():
    db.reset_game()
    result = engine.simulate_day(42, 1)
    calc = result.revenue - result.cogs - result.rent - result.writeoffs
    assert abs(calc - result.net_profit) < 0.01
    assert result.sold_qty > 0
    reports = db.get_daily_reports()
    assert len(reports) == 1 and reports[0]["day"] == 1
    assert db.get_game_state()["day"] == 2


def test_autoprice_respects_rule_config():
    db.reset_game()
    db.update_game_state(level=3)
    db.save_automation_rule("coffee", "autoprice", True,
                            {"min_price_mult": 1.9, "max_price_mult": 1.95})
    db.add_inventory("coffee", 600, 340.0, 60)
    db.set_price("coffee", 650.0)
    actions = engine.run_autoprice({"level": 3}, {"coffee": 10}, {"coffee": 0}, {"coffee": 600})
    assert actions
    assert actions[0]["new_price"] > 640  # пол из конфига, не 340*1.05


def test_adaptation_reset_logs_real_old_weights():
    db.reset_game()
    db.update_adaptation_weight("Свежие", 1.4)
    engine.reset_adaptation()
    log = db.get_adaptation_log()
    entry = [e for e in log if e["category"] == "Свежие"]
    assert entry and entry[0]["old_weight"] == 1.4 and entry[0]["new_weight"] == 1.0
