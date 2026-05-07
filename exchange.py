from __future__ import annotations

import random
from datetime import date, timedelta

from config import BASE_RATES


def get_daily_rates(for_date: date | None = None) -> dict[str, float]:
    if for_date is None:
        for_date = date.today()
    rng = random.Random(for_date.toordinal())
    return {
        currency: round(base + rng.uniform(-0.08, 0.08), 4)
        for currency, base in BASE_RATES.items()
    }


def get_rate_to_pln(currency: str, rates: dict[str, float]) -> float:
    if currency == "PLN":
        return 1.0
    if currency not in rates:
        raise KeyError(f"Brak kursu dla waluty {currency}")
    return rates[currency]


def get_cross_rate(
    from_currency: str,
    to_currency: str,
    rates: dict[str, float],
) -> float:
    return round(
        get_rate_to_pln(from_currency, rates) / get_rate_to_pln(to_currency, rates),
        6,
    )


def normalize_transaction(transaction: dict) -> dict:
    if "from_currency" in transaction and "to_currency" in transaction:
        normalized = dict(transaction)
        normalized.setdefault("exchange_rate", normalized.get("rate", 1.0))
        normalized.setdefault("source_amount", normalized.get("amount", 0.0))
        normalized.setdefault(
            "gross_target_amount",
            normalized.get("target_amount", 0.0),
        )
        normalized.setdefault(
            "target_amount",
            normalized.get("gross_target_amount", 0.0),
        )
        return normalized

    currency = transaction.get("currency", "PLN")
    tx_type = transaction.get("type", "K")
    if tx_type == "K":
        from_currency = "PLN"
        to_currency = currency
        source_amount = transaction.get("amount_pln", 0.0)
        target_amount = transaction.get("amount", 0.0)
    else:
        from_currency = currency
        to_currency = "PLN"
        source_amount = transaction.get("amount", 0.0)
        target_amount = transaction.get("amount_pln", 0.0)

    exchange_rate = 0.0
    if source_amount:
        exchange_rate = round(target_amount / source_amount, 6)

    normalized = dict(transaction)
    normalized.update({
        "from_currency": from_currency,
        "to_currency": to_currency,
        "source_amount": source_amount,
        "target_amount": target_amount,
        "gross_target_amount": target_amount,
        "exchange_rate": exchange_rate,
    })
    return normalized


def get_transaction_type_label(transaction: dict) -> str:
    if transaction.get("type", "K") == "K":
        return "Kupno"
    return "Sprzedaz"