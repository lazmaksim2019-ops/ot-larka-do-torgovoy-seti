from dataclasses import dataclass
from typing import List, Dict, Any

@dataclass
class Product:
    id: str
    name: str
    category: str
    base_buy_price: float
    base_sell_price: float
    base_demand: int
    elasticity: float
    shelf_life: int

@dataclass
class Supplier:
    id: str
    name: str
    price_multiplier: float
    delivery_days: int
    min_order: float
    discount_threshold: float = 0
    discount_percent: float = 0

@dataclass
class Level:
    id: int
    name: str
    capacity: int
    rent: float
    base_traffic: int
    upgrade_cost: float
    revenue_threshold: float

PRODUCTS: List[Product] = [
    Product("bread", "Хлеб", "Свежие", 35.0, 55.0, 22, 1.2, 3),
    Product("milk", "Молоко", "Молочные и яйца", 55.0, 85.0, 18, 1.5, 5),
    Product("eggs", "Яйца", "Молочные и яйца", 70.0, 110.0, 12, 1.0, 7),
    Product("cheese", "Сыр", "Молочные и яйца", 280.0, 450.0, 7, 1.8, 14),
    Product("sausage", "Колбаса", "Мясные", 220.0, 360.0, 6, 2.0, 10),
    Product("coffee", "Кофе", "Напитки", 350.0, 550.0, 5, 2.2, 60),
    Product("tea", "Чай", "Напитки", 180.0, 280.0, 6, 1.6, 90),
    Product("sugar", "Сахар", "Бакалея", 45.0, 70.0, 10, 0.8, 180),
    Product("pasta", "Макароны", "Бакалея", 55.0, 85.0, 9, 0.9, 180),
    Product("chocolate", "Шоколад", "Сладости", 90.0, 150.0, 8, 1.4, 90),
    Product("juice", "Сок", "Напитки", 85.0, 130.0, 10, 1.3, 30),
    Product("water", "Вода", "Напитки", 25.0, 40.0, 15, 1.0, 180),
]

SUPPLIERS: List[Supplier] = [
    Supplier("optibase", "ОптБаза", 0.92, 2, 15000),
    Supplier("freshprod", "СвежеПродукт", 1.08, 1, 5000),
    Supplier("distplus", "Дистрибьютор Плюс", 1.0, 1, 8000, 50000, 0.05),
]

LEVELS: List[Level] = [
    Level(1, "Ларёк", 450, 800, 60, 0, 0),
    Level(2, "Магазин", 1200, 2500, 140, 100000, 200000),
    Level(3, "Супермаркет", 3000, 7000, 320, 400000, 1500000),
    Level(4, "Торговая сеть", 7000, 18000, 750, 1200000, 5000000),
]

CATEGORIES = [
    "Свежие",
    "Молочные и яйца",
    "Мясные",
    "Бакалея",
    "Напитки",
    "Сладости",
]

DAYS_OF_WEEK = ["понедельник", "вторник", "среда", "четверг", "пятница", "суббота", "воскресенье"]

WEEKDAY_FACTORS = {
    0: 0.92,
    1: 1.0,
    2: 1.0,
    3: 1.0,
    4: 1.0,
    5: 1.25,
    6: 1.1,
}

EVENTS = [
    {"id": "normal", "name": "Обычный день", "traffic_mult": 1.0, "demand_mods": {}, "probability": 0.55},
    {"id": "rain", "name": "Дождь", "traffic_mult": 0.85, "demand_mods": {}, "probability": 0.15},
    {"id": "holiday", "name": "Праздник", "traffic_mult": 1.35, "demand_mods": {"Сладости": 1.4, "Напитки": 1.3}, "probability": 0.1},
    {"id": "fair", "name": "Ярмарка рядом", "traffic_mult": 1.2, "demand_mods": {}, "probability": 0.08},
    {"id": "repair", "name": "Ремонт дороги", "traffic_mult": 0.75, "demand_mods": {}, "probability": 0.07},
    {"id": "hot", "name": "Жаркий день", "traffic_mult": 1.0, "demand_mods": {"Напитки": 1.6}, "probability": 0.05},
]

def get_product(pid: str) -> Product:
    for p in PRODUCTS:
        if p.id == pid:
            return p
    raise KeyError(pid)

def get_supplier(sid: str) -> Supplier:
    for s in SUPPLIERS:
        if s.id == sid:
            return s
    raise KeyError(sid)

def get_level(lid: int) -> Level:
    for l in LEVELS:
        if l.id == lid:
            return l
    raise KeyError(lid)

def get_categories() -> List[str]:
    return CATEGORIES[:]

def get_day_name(day: int) -> str:
    return DAYS_OF_WEEK[(day - 1) % 7]

def get_weekday_factor(day: int) -> float:
    return WEEKDAY_FACTORS[(day - 1) % 7]

def get_event_for_day(seed: int, day: int) -> Dict[str, Any]:
    import random
    r = random.Random(seed * 10000 + day)
    roll = r.random()
    cum = 0.0
    for ev in EVENTS:
        cum += ev["probability"]
        if roll < cum:
            return ev
    return EVENTS[0]

def stable_hash(text: str) -> int:
    h = 0
    for ch in text:
        h = (h * 31 + ord(ch)) % 100000
    return h

def get_supplier_price(base_price: float, supplier: Supplier, seed: int, day: int, product_id: str = "") -> float:
    import random
    r = random.Random(seed * 100000 + day * 1000 + stable_hash(supplier.id + product_id))
    variation = r.uniform(-0.04, 0.04)
    mult = supplier.price_multiplier * (1 + variation)
    price = base_price * mult
    return round(price, 2)

def get_all_supplier_prices(seed: int, day: int) -> Dict[str, Dict[str, float]]:
    result = {}
    for supplier in SUPPLIERS:
        prices = {}
        for product in PRODUCTS:
            prices[product.id] = get_supplier_price(product.base_buy_price, supplier, seed, day, product.id)
        result[supplier.id] = prices
    return result