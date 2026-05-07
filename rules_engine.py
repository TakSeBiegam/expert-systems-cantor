from __future__ import annotations

from datetime import date, timedelta

from experta import Fact, KnowledgeEngine, MATCH, NOT, Rule, TEST  # type: ignore

from config import THRESHOLD_200K, THRESHOLD_REGULAR_COUNT, THRESHOLD_VIP


class ClientFact(Fact):
    """Wyliczone statystyki klienta używane przez reguły prowizji."""


class HistoricalTransactionFact(Fact):
    """Historyczna transakcja klienta przekazana do silnika jako surowy fakt."""


class TransactionFact(Fact):
    """Bieżąca transakcja przekazywana do silnika reguł."""


class Promotion(Fact):
    """Wynik działania silnika reguł."""


class KantorEngine(KnowledgeEngine):
    @Rule(
        NOT(ClientFact()),
        TransactionFact(
            client_id=MATCH.client_id,
            amount_pln=MATCH.current_amount_pln,
            reference_date=MATCH.reference_date,
        ),
        salience=100,
    )
    def policz_statystyki_klienta(self, client_id, current_amount_pln, reference_date):
        cutoff = (date.fromisoformat(reference_date) - timedelta(days=30)).isoformat()
        history = [
            fact
            for fact in self.facts.values()
            if isinstance(fact, HistoricalTransactionFact) and fact["client_id"] == client_id
        ]
        recent_amounts = [
            fact["amount_pln"]
            for fact in history
            if fact["date"] >= cutoff
        ]
        transaction_count = len(history)
        volume_30d_pln = sum(recent_amounts) + current_amount_pln

        print(
            f"    [Experta] Statystyki klienta: transakcje={transaction_count}, "
            f"wolumen30d={volume_30d_pln:,.2f} PLN"
        )
        self.declare(ClientFact(
            transaction_count=transaction_count,
            volume_30d_pln=volume_30d_pln,
        ))

    @Rule(
        ClientFact(transaction_count=MATCH.cnt, volume_30d_pln=MATCH.vol),
        TEST(lambda cnt, vol: cnt < THRESHOLD_REGULAR_COUNT and vol < THRESHOLD_200K),
        salience=0,
    )
    def prowizja_bazowa(self, cnt, vol):
        print(
            f"    [Experta] Regula: PROWIZJA BAZOWA "
            f"(transakcje={cnt}, wolumen30d={vol:,.2f} PLN)"
        )
        self.declare(Promotion(
            name="prowizja_bazowa",
            commission_rate=0.002,
            description="Prowizja bazowa: 0.20%",
        ))

    @Rule(
        ClientFact(transaction_count=MATCH.cnt, volume_30d_pln=MATCH.vol),
        TEST(lambda cnt, vol: cnt >= THRESHOLD_REGULAR_COUNT and vol < THRESHOLD_200K),
        salience=10,
    )
    def staly_klient(self, cnt, vol):
        print(
            f"    [Experta] Regula: STALY KLIENT "
            f"(transakcje={cnt}, wolumen30d={vol:,.2f} PLN)"
        )
        self.declare(Promotion(
            name="staly_klient",
            commission_rate=0.00175,
            description=f"Staly klient ({cnt} transakcji): 0.175%",
        ))

    @Rule(
        ClientFact(transaction_count=MATCH.cnt, volume_30d_pln=MATCH.vol),
        TEST(lambda cnt, vol: THRESHOLD_200K <= vol < THRESHOLD_VIP),
        salience=20,
    )
    def prog_200k(self, cnt, vol):
        print(
            f"    [Experta] Regula: PROG 200k PLN/30d "
            f"(transakcje={cnt}, wolumen30d={vol:,.2f} PLN)"
        )
        self.declare(Promotion(
            name="prog_200k",
            commission_rate=0.0015,
            description=f"Prog 200 000 PLN/30 dni (wolumen: {vol:,.2f} PLN): 0.15%",
        ))

    @Rule(
        ClientFact(transaction_count=MATCH.cnt, volume_30d_pln=MATCH.vol),
        TEST(lambda cnt, vol: vol >= THRESHOLD_VIP),
        salience=30,
    )
    def vip(self, cnt, vol):
        print(
            f"    [Experta] Regula: VIP "
            f"(transakcje={cnt}, wolumen30d={vol:,.2f} PLN)"
        )
        self.declare(Promotion(
            name="vip",
            commission_rate=0.001,
            description=f"VIP >= 500 000 PLN/30 dni (wolumen: {vol:,.2f} PLN): 0.10%",
        ))


def evaluate_commission(
    transactions: list[dict],
    client_id: str,
    reference_date: date,
    tx_type: str,
    currency: str,
    amount: float,
    amount_pln: float,
    rate: float,
) -> dict:
    engine = KantorEngine()
    engine.reset()

    for transaction in transactions:
        engine.declare(HistoricalTransactionFact(
            client_id=transaction["client_id"],
            date=transaction["date"],
            amount_pln=transaction["amount_pln"],
        ))

    engine.declare(TransactionFact(
        client_id=client_id,
        reference_date=reference_date.isoformat(),
        type=tx_type,
        currency=currency,
        amount=amount,
        amount_pln=amount_pln,
        rate=rate,
    ))
    engine.run()

    client_stats: dict | None = None
    promotion: dict | None = None
    for fact in engine.facts.values():
        if isinstance(fact, ClientFact):
            client_stats = dict(fact)
        if isinstance(fact, Promotion):
            promotion = dict(fact)

    if promotion is not None:
        if client_stats is not None:
            promotion.update({
                "transaction_count": client_stats["transaction_count"],
                "volume_30d_pln": client_stats["volume_30d_pln"],
            })
        return promotion

    fallback = {
        "name": "bazowa_fallback",
        "commission_rate": 0.002,
        "description": "Prowizja bazowa: 0.20%",
    }
    if client_stats is not None:
        fallback.update({
            "transaction_count": client_stats["transaction_count"],
            "volume_30d_pln": client_stats["volume_30d_pln"],
        })
    return fallback