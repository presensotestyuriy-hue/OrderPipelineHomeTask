from __future__ import annotations

import random

# TODO: should be stored somewhere else, this is done for example.
MENU_ITEMS = [
    ("Margherita Pizza", 12.5),
    ("Cheez Pizza", 12.99),
    ("Pepperoni Pizza", 14),
    ("Caesar Salad", 8.5),
    ("Cheeseburger", 11),
    ("Veggie Burger", 10.5),
    ("Pad Thai", 13),
    ("Sushi Combo", 18),
    ("Tacos", 9.5),
    ("Ramen", 12),
    ("Falafel Wrap", 8),
    ("Fries", 4.5),
    ("Soda", 2.5),
    ("Iced Tea", 3),
    ("Cheesecake", 6.5),
    ("Brownie", 5),
]

FIRST_NAMES = ["Alex", "Jordan", "Sam", "Taylor", "Morgan", "Casey", "Riley", "Jamie", "Drew", "Avery"]
LAST_NAMES = ["Chen", "Patel", "Garcia", "Kim", "Nguyen", "Smith", "Brown", "Diaz", "Kowalski", "Novak"]


def random_order_payload() -> dict:
    customer_name = f"{random.choice(FIRST_NAMES)} {random.choice(LAST_NAMES)}"
    items = [
        {"name": name, "quantity": random.randint(1, 3), "unit_price": price}
        for name, price in random.sample(MENU_ITEMS, k=random.randint(1, 4))
    ]
    return {"customer_name": customer_name, "items": items}
