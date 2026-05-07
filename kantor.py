#!/usr/bin/env python3
"""Aurora - CLI systemu wymiany walut."""

from __future__ import annotations

from datetime import date, datetime, timedelta

from config import (
    BASE_RATES,
    COMPANY_NAME,
    DATA_DIR,
    SUPPORTED_CURRENCIES,
    THRESHOLD_200K,
    THRESHOLD_REGULAR_COUNT,
    THRESHOLD_VIP,
)
from exchange import (
    get_cross_rate,
    get_daily_rates,
    get_rate_to_pln,
    get_transaction_type_label,
    normalize_transaction,
)
from pdf_report import generate_pdf
from rules_engine import evaluate_commission
from storage import load_clients, load_transactions, save_clients, save_transactions


def print_header() -> None:
    print("\n" + "=" * 57)
    print(f"          {COMPANY_NAME.upper()} -- System Wymiany Walut")
    print("=" * 57)


def print_rates(rates: dict[str, float]) -> None:
    today = date.today().isoformat()
    print(f"\n  Kursy walut na dzien {today}:")
    print("    PLN/PLN:  1.0000  (waluta bazowa systemu)")
    for currency in BASE_RATES:
        rate = rates[currency]
        diff = rate - BASE_RATES[currency]
        sign = "+" if diff >= 0 else ""
        print(
            f"    {currency}/PLN:  {rate:.4f}  "
            f"(baza {BASE_RATES[currency]:.2f},  zmiana {sign}{diff:.4f})"
        )
    print("    Kursy miedzy walutami obliczane sa przez PLN (kurs krzyzowy).")


def print_rules_summary() -> None:
    print("\n  Reguly prowizji:")
    print("  " + "-" * 55)
    print(f"  {'Regula':<20} {'Warunek':<30} {'Prowizja':>8}")
    print("  " + "-" * 55)
    print(f"  {'Prowizja bazowa':<20} {'cnt<5 i vol<200k PLN':<30} {'0.20%':>8}")
    print(f"  {'Staly klient':<20} {'cnt>=5 i vol<200k PLN':<30} {'0.175%':>8}")
    print(f"  {'Prog 200k':<20} {'200k<=vol<500k PLN/30d':<30} {'0.15%':>8}")
    print(f"  {'VIP':<20} {'vol>=500k PLN/30d':<30} {'0.10%':>8}")
    print("  " + "-" * 55)
    print(f"  Parametry kluczowe:")
    print(f"    - cnt       : calkowita liczba zatwierdzonych transakcji klienta")
    print(f"    - vol (30d) : PLN z ostatnich 30 dni + biezaca transakcja")
    print(f"    - progi     : {THRESHOLD_REGULAR_COUNT} transakcji / "
          f"{THRESHOLD_200K:,.0f} PLN / {THRESHOLD_VIP:,.0f} PLN")


def select_client(clients: dict[str, dict]) -> tuple[str, dict]:
    print("\n  Klienci w systemie:")
    if clients:
        for cid, c in clients.items():
            print(f"    [{cid}]  {c['name']}  (od {c.get('created_at','?')})")
    else:
        print("    (brak klientow -- wybierz [N] aby dodac)")
    print("    [N]  Nowy klient")

    while True:
        choice = input("\n  Wybierz ID klienta lub [N]: ").strip()
        if choice.upper() == "N":
            cid = input("  ID klienta (np. JK01): ").strip()
            if not cid:
                print("  [!] ID nie moze byc puste.")
                continue
            if cid in clients:
                print(f"  Klient '{clients[cid]['name']}' ({cid}) juz istnieje.")
                return cid, clients[cid]
            name = input(f"  Imie i nazwisko dla '{cid}': ").strip() or cid
            clients[cid] = {
                "id": cid,
                "name": name,
                "created_at": date.today().isoformat(),
            }
            save_clients(clients)
            print(f"  Klient '{name}' ({cid}) dodany.")
            return cid, clients[cid]
        elif choice in clients:
            return choice, clients[choice]
        else:
            print(f"  [!] Klient '{choice}' nie istnieje. Wybierz z listy lub [N].")

# ===========================================================
# Transakcja
# ===========================================================

def perform_transaction(
    clients: dict,
    transactions: list[dict],
    rates: dict[str, float],
) -> None:
    print("\n  --- Nowa transakcja ---")
    client_id, client = select_client(clients)

    tx_type = ""
    while tx_type not in ("K", "S"):
        tx_type = input(
            "  Typ transakcji [K=kupno waluty docelowej / S=sprzedaz waluty zrodlowej]: "
        ).strip().upper()

    print(f"  Dostepne waluty: {', '.join(SUPPORTED_CURRENCIES)}")
    source_currency = input("  Waluta zrodlowa (oddajesz): ").strip().upper()
    target_currency = input("  Waluta docelowa (otrzymujesz): ").strip().upper()
    if source_currency not in SUPPORTED_CURRENCIES:
        print(
            f"  [!] Nieznana waluta zrodlowa '{source_currency}'. "
            f"Dostepne: {', '.join(SUPPORTED_CURRENCIES)}."
        )
        return
    if target_currency not in SUPPORTED_CURRENCIES:
        print(
            f"  [!] Nieznana waluta docelowa '{target_currency}'. "
            f"Dostepne: {', '.join(SUPPORTED_CURRENCIES)}."
        )
        return
    if source_currency == target_currency:
        print("  [!] Waluta zrodlowa i docelowa musza byc rozne.")
        return

    try:
        source_amount = float(
            input(f"  Kwota zrodlowa ({source_currency}): ").strip().replace(",", ".")
        )
        if source_amount <= 0:
            raise ValueError("kwota musi byc dodatnia")
    except ValueError as exc:
        print(f"  [!] Nieprawidlowa kwota ({exc}).")
        return

    source_rate_pln = get_rate_to_pln(source_currency, rates)
    target_rate_pln = get_rate_to_pln(target_currency, rates)
    exchange_rate = get_cross_rate(source_currency, target_currency, rates)
    amount_pln = round(source_amount * source_rate_pln, 2)

    print("\n  Obliczam prowizje (silnik Experta):")
    promotion = evaluate_commission(
        transactions,
        client_id,
        date.today(),
        tx_type,
        f"{source_currency}/{target_currency}",
        source_amount,
        amount_pln,
        exchange_rate,
    )
    commission_pln = round(amount_pln * promotion["commission_rate"], 2)
    gross_target_amount = round(source_amount * exchange_rate, 2)
    net_target_amount = round((amount_pln - commission_pln) / target_rate_pln, 2)

    tx_label = get_transaction_type_label({"type": tx_type})
    print(f"\n  +-- Podsumowanie transakcji {'=' * 30}")
    print(f"  | Klient        : {client['name']} ({client_id})")
    print(f"  | Typ           : {tx_label}")
    print(f"  | Relacja       : {source_currency} -> {target_currency}")
    print(f"  | Kurs krzyzowy : 1 {source_currency} = {exchange_rate:.6f} {target_currency}")
    print(f"  | Kwota in      : {source_amount:>12,.2f} {source_currency}")
    print(f"  | Kwota out     : {gross_target_amount:>12,.2f} {target_currency} brutto")
    print(f"  | Otrzyma       : {net_target_amount:>12,.2f} {target_currency} netto")
    print(f"  | Wartosc PLN   : {amount_pln:,.2f} PLN")
    print(f"  |")
    print(f"  | Zastosowana regula (Experta):")
    print(f"  |   {promotion['description']}")
    print(f"  | Prowizja      : {commission_pln:,.2f} PLN")
    print(f"  | Wolumen 30d   : {promotion['volume_30d_pln']:,.2f} PLN")
    print(f"  | L. transakcji : {promotion['transaction_count'] + 1}")
    print(f"  +{'=' * 50}")

    confirm = input("\n  Zatwierdzic transakcje? [T/N]: ").strip().upper()
    if confirm != "T":
        print("  Anulowano.")
        return

    tx_id = f"{client_id}_{datetime.now().strftime('%Y%m%d%H%M%S%f')}"[:28]
    tx: dict = {
        "id": tx_id,
        "client_id": client_id,
        "date": date.today().isoformat(),
        "type": tx_type,
        "from_currency": source_currency,
        "to_currency": target_currency,
        "source_amount": source_amount,
        "gross_target_amount": gross_target_amount,
        "target_amount": net_target_amount,
        "exchange_rate": exchange_rate,
        "source_rate_pln": source_rate_pln,
        "target_rate_pln": target_rate_pln,
        "amount_pln": amount_pln,
        "commission_rate": promotion["commission_rate"],
        "commission_pln": commission_pln,
        "promotion_name": promotion["name"],
        "promotion_description": promotion["description"],
    }
    transactions.append(tx)
    save_transactions(transactions)
    print(f"  [OK] Transakcja zapisana (ID: {tx_id})")

# ===========================================================
# Historia transakcji
# ===========================================================

def show_history(clients: dict, transactions: list[dict]) -> None:
    print("\n  --- Historia transakcji ---")
    client_id, client = select_client(clients)

    client_txs = [
        normalize_transaction(t)
        for t in sorted(
            [t for t in transactions if t["client_id"] == client_id],
            key=lambda x: x["date"],
        )
    ]
    if not client_txs:
        print("  Brak transakcji dla tego klienta.")
        return

    cutoff = (date.today() - timedelta(days=30)).isoformat()
    vol_30d = sum(t["amount_pln"] for t in client_txs if t["date"] >= cutoff)

    print(f"\n  Klient: {client['name']} ({client_id})")
    print(f"  Transakcji lacznie: {len(client_txs)}  |  Wolumen 30d: {vol_30d:,.2f} PLN")
    print()

    hdr = (
        f"  {'Data':<12}{'Typ':<11}{'Para':<12}"
        f"{'Kwota in':>14}  {'Kurs':>10}  {'Kwota out':>14}  {'PLN':>12}  {'Prow.':>9}  Regula"
    )
    print(hdr)
    print("  " + "-" * 118)

    total_pln = total_commission = 0.0
    for t in client_txs:
        label = get_transaction_type_label(t)
        pair = f"{t['from_currency']}->{t['to_currency']}"
        print(
            f"  {t['date']:<12}{label:<11}{pair:<12}"
            f"{t['source_amount']:>14,.2f}  {t['exchange_rate']:>10.4f}  "
            f"{t['target_amount']:>14,.2f}  {t['amount_pln']:>12,.2f}  {t['commission_pln']:>9,.2f}  "
            f"{t.get('promotion_name', '?')}"
        )
        total_pln += t["amount_pln"]
        total_commission += t["commission_pln"]

    print("  " + "-" * 118)
    print(
        f"  {'SUMA':<61}{'':>14}  {'':>10}  "
        f"{total_pln:>12,.2f}  {total_commission:>9,.2f}"
    )

# ===========================================================
# Main
# ===========================================================

def main() -> None:
    print_header()
    DATA_DIR.mkdir(parents=True, exist_ok=True)

    clients = load_clients()
    transactions = load_transactions()
    rates = get_daily_rates()
    print_rates(rates)

    while True:
        print("\n  === Menu glowne ================================")
        print("  [1]  Nowa wymiana walut (dowolna para)")
        print("  [2]  Historia transakcji klienta")
        print("  [3]  Generuj raport PDF")
        print("  [4]  Pokaz kursy dnia")
        print("  [5]  Pokaz reguly prowizji")
        print("  [Q]  Wyjscie")
        print("  ================================================")
        choice = input("\n  Wybor: ").strip().upper()

        if choice == "1":
            transactions = load_transactions()
            perform_transaction(clients, transactions, rates)
        elif choice == "2":
            transactions = load_transactions()
            show_history(clients, transactions)
        elif choice == "3":
            transactions = load_transactions()
            print("\n  --- Generuj PDF ---")
            if not clients:
                print("  Brak klientow w systemie.")
            else:
                client_id, client = select_client(clients)
                output_path = DATA_DIR / f"raport_{client_id}_{date.today().isoformat()}.pdf"
                generate_pdf(client_id, client["name"], transactions, output_path)
        elif choice == "4":
            print_rates(rates)
        elif choice == "5":
            print_rules_summary()
        elif choice == "Q":
            print("\n  Do widzenia!\n")
            break
        else:
            print("  Nieznana opcja.")


if __name__ == "__main__":
    main()
