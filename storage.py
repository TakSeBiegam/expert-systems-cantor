from __future__ import annotations

import json
from pathlib import Path

from config import CLIENTS_FILE, DATA_DIR, TRANSACTIONS_FILE


def _load_json(path: Path):
    if path.exists():
        with open(path, encoding="utf-8") as file_obj:
            return json.load(file_obj)
    return {} if path.stem == "clients" else []


def _save_json(path: Path, data) -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as file_obj:
        json.dump(data, file_obj, ensure_ascii=False, indent=2)


def load_transactions() -> list[dict]:
    return _load_json(TRANSACTIONS_FILE)


def load_clients() -> dict[str, dict]:
    return _load_json(CLIENTS_FILE)


def save_transactions(transactions: list[dict]) -> None:
    _save_json(TRANSACTIONS_FILE, transactions)


def save_clients(clients: dict[str, dict]) -> None:
    _save_json(CLIENTS_FILE, clients)