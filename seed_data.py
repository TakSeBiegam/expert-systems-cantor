"""
seed_data.py -- Tworzy dane testowe: 4 klientow + historyczne transakcje.
Uruchomic raz: python seed_data.py
Dane zapisuja sie do data/clients.json i data/transactions.json.
"""
import json
import random
from datetime import date, timedelta

from config import CLIENTS_FILE, DATA_DIR, TRANSACTIONS_FILE
from exchange import get_cross_rate, get_daily_rates, get_rate_to_pln
from rules_engine import evaluate_commission

# -----------------------------------------------------------
# Klienci
# -----------------------------------------------------------
CLIENTS = {
    "AN01": {"id": "AN01", "name": "Anna Nowak",      "created_at": "2025-06-10"},
    "PK02": {"id": "PK02", "name": "Piotr Kowalski",  "created_at": "2025-09-01"},
    "MZ03": {"id": "MZ03", "name": "Marta Zawadzka",  "created_at": "2024-03-15"},
    "TW04": {"id": "TW04", "name": "Tomasz Wisniewski","created_at": "2023-11-20"},
}

# -----------------------------------------------------------
# Definicje transakcji historycznych
# (data jako delta od dzisiaj, np. -90 = 90 dni temu)
# -----------------------------------------------------------
TODAY = date(2026, 5, 5)  # data biezaca

RAW_TRANSACTIONS = [
    # AN01 -- nowy klient, 3 transakcje, wolumen ~30k PLN/30d -> prowizja_bazowa
    ("AN01", -60,  "K", "PLN", "USD",  4000),
    ("AN01", -45,  "K", "EUR", "PLN",   500),
    ("AN01", -10,  "S", "USD", "CAD",   300),

    # PK02 -- staly klient, 8 transakcji, wolumen ~90k PLN/30d -> staly_klient
    ("PK02", -180, "K", "PLN", "USD", 20000),
    ("PK02", -150, "K", "PLN", "EUR", 13000),
    ("PK02", -120, "S", "USD", "PLN",  2000),
    ("PK02", -90,  "K", "EUR", "USD",  4000),
    ("PK02", -60,  "K", "CAD", "EUR",  7000),
    ("PK02", -25,  "S", "EUR", "PLN",  1000),
    ("PK02", -15,  "K", "PLN", "CAD", 15000),
    ("PK02", -5,   "K", "USD", "EUR",  3000),

    # MZ03 -- klient z progiem 200k, wolumen ~250k PLN/30d -> prog_200k
    ("MZ03", -200, "K", "PLN", "USD", 40000),
    ("MZ03", -180, "K", "PLN", "EUR", 35000),
    ("MZ03", -120, "S", "USD", "PLN",  5000),
    ("MZ03", -20,  "K", "PLN", "USD", 120000),
    ("MZ03", -10,  "K", "PLN", "EUR", 85000),
    ("MZ03", -3,   "K", "EUR", "USD", 10000),

    # TW04 -- VIP, wolumen >500k PLN/30d -> vip
    ("TW04", -365, "K", "PLN", "USD", 200000),
    ("TW04", -300, "K", "PLN", "EUR", 170000),
    ("TW04", -240, "S", "USD", "PLN",  20000),
    ("TW04", -180, "K", "PLN", "USD", 250000),
    ("TW04", -90,  "K", "EUR", "USD", 30000),
    ("TW04", -25,  "K", "PLN", "USD", 320000),
    ("TW04", -15,  "K", "PLN", "EUR", 170000),
    ("TW04", -5,   "K", "USD", "CAD", 30000),
]

# -----------------------------------------------------------
# Generowanie
# -----------------------------------------------------------

def build_seed():
    DATA_DIR.mkdir(parents=True, exist_ok=True)

    transactions: list[dict] = []

    for (client_id, day_delta, tx_type, from_currency, to_currency, source_amount) in RAW_TRANSACTIONS:
        tx_date = TODAY + timedelta(days=day_delta)
        rates = get_daily_rates(tx_date)
        source_rate_pln = get_rate_to_pln(from_currency, rates)
        target_rate_pln = get_rate_to_pln(to_currency, rates)
        exchange_rate = get_cross_rate(from_currency, to_currency, rates)
        amount_pln = round(source_amount * source_rate_pln, 2)

        promotion = evaluate_commission(
            transactions,
            client_id,
            tx_date,
            tx_type,
            f"{from_currency}/{to_currency}",
            float(source_amount),
            amount_pln,
            exchange_rate,
        )
        commission_pln = round(amount_pln * promotion["commission_rate"], 2)
        gross_target_amount = round(source_amount * exchange_rate, 2)
        target_amount = round((amount_pln - commission_pln) / target_rate_pln, 2)

        rng = random.Random(f"{client_id}{tx_date}{from_currency}{to_currency}{source_amount}")
        tx_id = f"{client_id}_{tx_date.strftime('%Y%m%d')}_{rng.randint(1000,9999)}"

        transactions.append({
            "id": tx_id,
            "client_id": client_id,
            "date": tx_date.isoformat(),
            "type": tx_type,
            "from_currency": from_currency,
            "to_currency": to_currency,
            "source_amount": float(source_amount),
            "gross_target_amount": gross_target_amount,
            "target_amount": target_amount,
            "exchange_rate": exchange_rate,
            "source_rate_pln": source_rate_pln,
            "target_rate_pln": target_rate_pln,
            "amount_pln": amount_pln,
            "commission_rate": promotion["commission_rate"],
            "commission_pln": commission_pln,
            "promotion_name": promotion["name"],
            "promotion_description": promotion["description"],
        })

    with open(CLIENTS_FILE, "w", encoding="utf-8") as f:
        json.dump(CLIENTS, f, ensure_ascii=False, indent=2)

    with open(TRANSACTIONS_FILE, "w", encoding="utf-8") as f:
        json.dump(transactions, f, ensure_ascii=False, indent=2)

    print(f"Zapisano {len(CLIENTS)} klientow i {len(transactions)} transakcji.")
    print()
    for cid, c in CLIENTS.items():
        ctxs = [t for t in transactions if t["client_id"] == cid]
        cutoff = (TODAY - timedelta(days=30)).isoformat()
        vol30 = sum(t["amount_pln"] for t in ctxs if t["date"] >= cutoff)
        last_rule = ctxs[-1]["promotion_name"] if ctxs else "-"
        print(
            f"  {cid}  {c['name']:<22}  "
            f"transakcje={len(ctxs):>2}  "
            f"vol30d={vol30:>12,.0f} PLN  "
            f"ostatnia_regula={last_rule}"
        )


if __name__ == "__main__":
    build_seed()
