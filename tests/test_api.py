import os
import tempfile

import pytest
from fastapi.testclient import TestClient

os.environ["GAME_DB"] = os.path.join(tempfile.gettempdir(), "test_game_api.db")

from backend.app import db
from backend.app.main import app


TEST_SESSION = "a" * 32
SESSION_DB = os.path.join(tempfile.gettempdir(), "sessions", TEST_SESSION + ".db")


@pytest.fixture(autouse=True)
def fresh_db():
    for path in (os.environ["GAME_DB"], SESSION_DB):
        if os.path.exists(path):
            os.remove(path)
    token = db.set_session_db_path(SESSION_DB)
    db.init_db()
    yield
    db.reset_session_db_path(token)


@pytest.fixture
def client():
    return TestClient(app, cookies={"laryok_session": TEST_SESSION})


def big_order(client, supplier_id="freshprod"):
    """Заказ выше минимума поставщика и в пределах вместимости ларька."""
    return client.post("/api/orders", json={
        "supplier_id": supplier_id,
        "items": [
            {"product_id": "cheese", "qty": 10},
            {"product_id": "coffee", "qty": 10},
            {"product_id": "bread", "qty": 20},
        ],
    })


def test_state_created_with_seed_and_starter_stock(client):
    data = client.get("/api/state").json()
    assert data["seed"] == 42
    assert data["day"] == 1
    assert data["cash"] == 100000
    assert data["reputation"] == 50
    assert data["level"] == 1
    assert len(data["products"]) == 12
    assert all(p["qty"] > 0 for p in data["products"])


def test_order_deducts_cash_and_arrives(client):
    cash_before = client.get("/api/state").json()["cash"]
    resp = big_order(client)
    assert resp.status_code == 200, resp.text
    order = resp.json()
    assert order["status"] == "in_transit"
    assert order["arrive_day"] == 2
    state = client.get("/api/state").json()
    assert abs(state["cash"] - (cash_before - order["total_cost"])) < 0.01
    cheese_before = next(p for p in state["products"] if p["id"] == "cheese")["qty"]

    client.post("/api/day/advance", json={})
    state = client.get("/api/state").json()
    cheese = next(p for p in state["products"] if p["id"] == "cheese")
    # сыр прибыл (+10), часть могла продаться за день
    assert cheese["qty"] > cheese_before - 10
    assert state["orders"] == []


def test_order_rejected_insufficient_funds(client):
    db.update_game_state(cash=1000)
    resp = big_order(client)
    assert resp.status_code == 400
    assert "недостаточно" in resp.json()["detail"].lower()


def test_order_rejected_below_minimum(client):
    resp = client.post("/api/orders", json={
        "supplier_id": "optibase",
        "items": [{"product_id": "bread", "qty": 10}],
    })
    assert resp.status_code == 400
    assert "минимальн" in resp.json()["detail"].lower()


def test_order_rejected_over_capacity(client):
    resp = client.post("/api/orders", json={
        "supplier_id": "freshprod",
        "items": [{"product_id": "water", "qty": 350}],
    })
    assert resp.status_code == 400
    assert "места" in resp.json()["detail"].lower()


def test_cancel_order_refunds(client):
    order = big_order(client).json()
    cash_before = client.get("/api/state").json()["cash"]
    resp = client.post(f"/api/orders/{order['id']}/cancel", json={})
    assert resp.status_code == 200
    assert resp.json()["refunded"] == order["total_cost"]
    cash_after = client.get("/api/state").json()["cash"]
    assert abs(cash_after - (cash_before + order["total_cost"])) < 0.01


def test_advance_day_report_balances(client):
    big_order(client)
    client.post("/api/day/advance", json={})
    report = client.post("/api/day/advance", json={}).json()
    calc = report["revenue"] - report["cogs"] - report["rent"] - report["writeoffs"]
    assert abs(calc - report["net_profit"]) < 0.01
    assert report["sold_qty"] > 0
    assert report["event"]["name"]


def test_sales_never_exceed_stock_and_cash_nonnegative(client):
    for _ in range(10):
        report = client.post("/api/day/advance", json={}).json()
        assert report["new_state"]["cash"] >= 0
        assert all(p["qty"] >= 0 for p in report["new_state"]["products"])


def test_autoorder_locked_on_level_1(client):
    resp = client.post("/api/automation", json={
        "product_id": "bread", "rule_type": "autoorder", "enabled": True,
        "config": {"min_stock": 50, "target_stock": 80, "supplier_id": "freshprod"},
    })
    assert resp.status_code == 400
    assert "Магазин" in resp.json()["detail"]


def test_autoorder_creates_order_on_level_2(client):
    db.update_game_state(cash=500000, total_revenue=400000)
    assert client.post("/api/level/upgrade", json={}).status_code == 200
    resp = client.post("/api/automation", json={
        "product_id": "bread", "rule_type": "autoorder", "enabled": True,
        "config": {"min_stock": 100, "target_stock": 150, "supplier_id": "freshprod"},
    })
    assert resp.status_code == 200, resp.text
    cash_before = client.get("/api/state").json()["cash"]
    report = client.post("/api/day/advance", json={}).json()
    auto = [a for a in report["automation_actions"] if a["type"] == "autoorder"]
    assert len(auto) == 1
    assert auto[0]["qty"] > 0 and auto[0]["cost"] > 0
    # деньги за автозаказ реально списаны
    assert report["new_state"]["cash"] < cash_before + report["revenue"]


def test_reset_adaptation(client):
    db.update_adaptation_weight("Свежие", 1.4)
    client.post("/api/adaptation/reset", json={})
    weights = client.get("/api/state").json()["adaptation_weights"]
    assert all(abs(w - 1.0) < 0.01 for w in weights.values())


def test_upgrade_level_rejected_without_conditions(client):
    resp = client.post("/api/level/upgrade", json={})
    assert resp.status_code == 400
    assert resp.json()["detail"]


def test_price_persists_and_validates(client):
    resp = client.post("/api/prices", json={"product_id": "bread", "price": 99})
    assert resp.status_code == 200
    state = client.get("/api/state").json()
    bread = next(p for p in state["products"] if p["id"] == "bread")
    assert bread["sell_price"] == 99
    # цена живёт отдельно от склада и переживает продажу всего остатка
    for _ in range(5):
        client.post("/api/day/advance", json={})
    state = client.get("/api/state").json()
    bread = next(p for p in state["products"] if p["id"] == "bread")
    assert bread["sell_price"] == 99
    resp = client.post("/api/prices", json={"product_id": "bread", "price": 99999})
    assert resp.status_code == 400


def test_game_reset_restores_start(client):
    client.post("/api/day/advance", json={})
    client.post("/api/prices", json={"product_id": "bread", "price": 99})
    resp = client.post("/api/game/reset", json={})
    state = resp.json()["new_state"]
    assert state["day"] == 1 and state["cash"] == 100000 and state["level"] == 1
    bread = next(p for p in state["products"] if p["id"] == "bread")
    assert bread["sell_price"] == bread["base_sell_price"]
    assert bread["qty"] > 0


def test_operations_ledger_reconciles_cash_stock_and_withdraw(client):
    client.post("/api/orders", json={"supplier_id": "distplus", "items": [
        {"product_id": "bread", "qty": 60}, {"product_id": "milk", "qty": 45},
        {"product_id": "water", "qty": 40}, {"product_id": "coffee", "qty": 12}]})
    client.post("/api/day/advance")
    state = client.get("/api/state").json()
    rec = state["reconciliation"]
    assert rec["cash_diff"] == 0
    assert rec["stock_diff"] == {}
    assert rec["operations_count"] > 20
    # вывод только заработанного, отдельно от кассы
    too_much = client.post("/api/withdraw", json={"amount": state["total_profit"] + 1000})
    assert too_much.status_code == 400
    cash_before = state["cash"]
    ok = client.post("/api/withdraw", json={"amount": 3000})
    assert ok.status_code == 200
    new_state = ok.json()["new_state"]
    assert new_state["player_money"] == 3000
    assert new_state["cash"] == round(cash_before - 3000, 2)
    assert new_state["reconciliation"]["cash_diff"] == 0
    assert new_state["reconciliation"]["player_money_diff"] == 0


def test_operations_search_and_filters(client):
    client.post("/api/day/advance")
    sales = client.get("/api/operations", params={"type": "sale"}).json()
    assert sales["total"] > 0
    assert all(op["type"] == "sale" and op["stock_delta"] < 0 for op in sales["items"])
    bread = client.get("/api/operations", params={"product_id": "bread"}).json()
    assert bread["total"] >= 2
    assert all(op["product_id"] == "bread" for op in bread["items"])
    found = client.get("/api/operations", params={"search": "Аренда"}).json()
    assert found["total"] == 1 and found["items"][0]["type"] == "rent"


def test_bulk_advance_generates_operations(client):
    client.post("/api/orders", json={"supplier_id": "optibase", "items": [
        {"product_id": pid, "qty": qty} for pid, qty in
        [("bread", 70), ("milk", 65), ("eggs", 30), ("water", 45),
         ("sugar", 30), ("pasta", 25), ("juice", 30), ("chocolate", 20)]]})
    before = client.get("/api/state").json()["reconciliation"]["operations_count"]
    result = client.post("/api/day/advance-bulk", json={"days": 7}).json()
    assert len(result["days"]) == 7
    state = result["new_state"]
    assert state["day"] == 8
    assert state["reconciliation"]["operations_count"] > before + 30
    assert state["reconciliation"]["cash_diff"] == 0
    assert state["reconciliation"]["stock_diff"] == {}


def test_each_visitor_has_own_game(client):
    from fastapi.testclient import TestClient
    from backend.app.main import app
    client.post("/api/day/advance")
    assert client.get("/api/state").json()["day"] == 2
    guest = TestClient(app)
    guest_state = guest.get("/api/state").json()
    assert guest_state["day"] == 1
    assert guest_state["cash"] == 100000
    guest.post("/api/day/advance")
    guest.post("/api/day/advance")
    assert guest.get("/api/state").json()["day"] == 3
    assert client.get("/api/state").json()["day"] == 2


def test_reorder_needed_one_click(client):
    client.post("/api/day/advance")
    result = client.post("/api/orders/reorder-needed")
    assert result.status_code == 200, result.text
    data = result.json()
    assert len(data["items"]) >= 4
    assert data["total_cost"] > 0
    state = data["new_state"]
    assert len(state["orders"]) == 1
    assert state["reconciliation"]["cash_diff"] == 0


def test_reorder_preview_and_supplier_choice(client):
    client.post("/api/day/advance")
    preview = client.get("/api/orders/reorder-preview").json()
    assert len(preview["items"]) >= 4
    assert len(preview["suppliers"]) == 3
    result = client.post("/api/orders/reorder-needed", json={"supplier_id": "optibase"})
    assert result.status_code == 200, result.text
    assert result.json()["supplier_name"] == "ОптБаза"


def test_volume_discount_order_reconciles_to_kopeck(client):
    resp = client.post("/api/orders", json={"supplier_id": "distplus", "items": [
        {"product_id": "coffee", "qty": 70}, {"product_id": "cheese", "qty": 80},
        {"product_id": "sausage", "qty": 80}]})
    assert resp.status_code == 200, resp.text
    assert resp.json()["discount"] > 0
    rec = client.get("/api/state").json()["reconciliation"]
    assert rec["cash_diff"] == 0
