from __future__ import annotations

from pathlib import Path

COMPANY_NAME = "Aurora"

DATA_DIR = Path(__file__).parent / "data"
TRANSACTIONS_FILE = DATA_DIR / "transactions.json"
CLIENTS_FILE = DATA_DIR / "clients.json"

BASE_RATES: dict[str, float] = {
    "USD": 4.05,
    "EUR": 4.25,
    "CAD": 2.95,
}
SUPPORTED_CURRENCIES: tuple[str, ...] = ("PLN", "USD", "EUR", "CAD")

THRESHOLD_REGULAR_COUNT: int = 5
THRESHOLD_200K: float = 200_000.0
THRESHOLD_VIP: float = 500_000.0