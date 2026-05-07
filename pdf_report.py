from __future__ import annotations

from datetime import date, datetime, timedelta

from config import COMPANY_NAME
from exchange import normalize_transaction

try:
    from reportlab.lib import colors  # type: ignore
    from reportlab.lib.enums import TA_LEFT, TA_RIGHT  # type: ignore
    from reportlab.lib.pagesizes import A4  # type: ignore
    from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet  # type: ignore
    from reportlab.platypus import (  # type: ignore
        Paragraph,
        SimpleDocTemplate,
        Spacer,
        Table,
        TableStyle,
    )
    PDF_AVAILABLE = True
except ImportError:
    PDF_AVAILABLE = False


def summarize_net_amounts_by_currency(transactions: list[dict]) -> str:
    totals: dict[str, float] = {}
    for transaction in transactions:
        currency = transaction["to_currency"]
        totals[currency] = totals.get(currency, 0.0) + transaction["target_amount"]
    return " | ".join(
        f"{currency}: {amount:,.2f}"
        for currency, amount in sorted(totals.items())
    )


def build_info_box(
    title: str,
    rows: list[tuple[str, str]],
    title_style: ParagraphStyle,
    label_style: ParagraphStyle,
    value_style: ParagraphStyle,
) -> Table:
    box_rows: list[list[object]] = [[Paragraph(title, title_style), ""]]
    for label, value in rows:
        box_rows.append([
            Paragraph(label, label_style),
            Paragraph(value, value_style),
        ])

    info_box = Table(box_rows, colWidths=[88, 170])
    info_box.setStyle(TableStyle([
        ("SPAN", (0, 0), (-1, 0)),
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#dfe8f3")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.HexColor("#16324f")),
        ("BOX", (0, 0), (-1, -1), 0.6, colors.HexColor("#9fb3c8")),
        ("INNERGRID", (0, 1), (-1, -1), 0.3, colors.HexColor("#c9d5e1")),
        ("BACKGROUND", (0, 1), (-1, -1), colors.HexColor("#f8fbff")),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("TOPPADDING", (0, 0), (-1, -1), 7),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 7),
        ("LEFTPADDING", (0, 0), (-1, -1), 8),
        ("RIGHTPADDING", (0, 0), (-1, -1), 8),
    ]))
    return info_box


def generate_pdf(client_id: str, client_name: str, transactions: list[dict], output_path) -> None:
    if not PDF_AVAILABLE:
        print("  [!] reportlab nie jest zainstalowany: pip install reportlab")
        return

    client_txs = [
        normalize_transaction(transaction)
        for transaction in sorted(
            [transaction for transaction in transactions if transaction["client_id"] == client_id],
            key=lambda transaction: transaction["date"],
        )
    ]
    if not client_txs:
        print("  Brak transakcji dla tego klienta.")
        return

    doc = SimpleDocTemplate(
        str(output_path),
        pagesize=A4,
        leftMargin=28,
        rightMargin=28,
        topMargin=26,
        bottomMargin=28,
    )
    styles = getSampleStyleSheet()
    elements: list = []
    title_style = ParagraphStyle(
        "InvoiceTitle",
        parent=styles["Title"],
        fontName="Helvetica-Bold",
        fontSize=22,
        leading=26,
        textColor=colors.white,
        alignment=TA_LEFT,
    )
    banner_meta_style = ParagraphStyle(
        "BannerMeta",
        parent=styles["Normal"],
        fontName="Helvetica",
        fontSize=9,
        leading=12,
        textColor=colors.white,
        alignment=TA_RIGHT,
    )
    box_title_style = ParagraphStyle(
        "BoxTitle",
        parent=styles["Normal"],
        fontName="Helvetica-Bold",
        fontSize=10,
        leading=12,
        textColor=colors.HexColor("#16324f"),
    )
    box_label_style = ParagraphStyle(
        "BoxLabel",
        parent=styles["Normal"],
        fontName="Helvetica-Bold",
        fontSize=8,
        leading=10,
        textColor=colors.HexColor("#5b7083"),
    )
    box_value_style = ParagraphStyle(
        "BoxValue",
        parent=styles["Normal"],
        fontName="Helvetica",
        fontSize=9,
        leading=11,
        textColor=colors.HexColor("#1f2933"),
    )
    table_cell_style = ParagraphStyle(
        "TableCell",
        parent=styles["Normal"],
        fontName="Helvetica",
        fontSize=7,
        leading=9,
        textColor=colors.HexColor("#23323f"),
    )
    table_cell_bold_style = ParagraphStyle(
        "TableCellBold",
        parent=table_cell_style,
        fontName="Helvetica-Bold",
    )
    note_style = ParagraphStyle(
        "NoteStyle",
        parent=styles["Normal"],
        fontName="Helvetica",
        fontSize=8,
        leading=11,
        textColor=colors.HexColor("#52606d"),
    )

    invoice_number = f"AUR/{date.today().strftime('%Y%m%d')}/{client_id}"
    banner = Table([
        [
            Paragraph(f"{COMPANY_NAME}<br/>RAPORT TRANSAKCJI", title_style),
            Paragraph(
                "Raport klienta<br/>"
                f"<b>{invoice_number}</b><br/>"
                f"Wygenerowano: {datetime.now().strftime('%Y-%m-%d %H:%M')}",
                banner_meta_style,
            ),
        ]
    ], colWidths=[315, 224])
    banner.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#16324f")),
        ("BOX", (0, 0), (-1, -1), 0.8, colors.HexColor("#16324f")),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("LEFTPADDING", (0, 0), (-1, -1), 14),
        ("RIGHTPADDING", (0, 0), (-1, -1), 14),
        ("TOPPADDING", (0, 0), (-1, -1), 16),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 16),
    ]))
    elements.append(banner)
    elements.append(Spacer(1, 14))

    cutoff = (date.today() - timedelta(days=30)).isoformat()
    total_pln = sum(transaction["amount_pln"] for transaction in client_txs)
    total_commission = sum(transaction["commission_pln"] for transaction in client_txs)
    volume_30d = sum(transaction["amount_pln"] for transaction in client_txs if transaction["date"] >= cutoff)
    total_net_target = summarize_net_amounts_by_currency(client_txs)
    last_promotion = client_txs[-1].get("promotion_name", "-")

    client_box = build_info_box(
        "Dane klienta",
        [
            ("Klient", client_name),
            ("ID", client_id),
            ("Od kiedy", client_txs[0]["date"]),
        ],
        box_title_style,
        box_label_style,
        box_value_style,
    )
    overview = Table([[client_box]], colWidths=[258, 281])
    overview.setStyle(TableStyle([
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
    ]))
    elements.append(overview)
    elements.append(Spacer(1, 14))

    headers = [
        "Data",
        "Relacja",
        "Kwota zrodlowa",
        "Kurs",
        "Kwota brutto",
        "Kwota netto",
        "Prowizja",
        "Regula",
    ]
    rows = [headers]

    for transaction in client_txs:
        rows.append([
            transaction["date"],
            Paragraph(
                f"{transaction['from_currency']} -> {transaction['to_currency']}",
                table_cell_bold_style,
            ),
            Paragraph(
                f"{transaction['source_amount']:,.2f} {transaction['from_currency']}",
                table_cell_style,
            ),
            Paragraph(
                f"1 {transaction['from_currency']} = {transaction['exchange_rate']:.4f} {transaction['to_currency']}",
                table_cell_style,
            ),
            Paragraph(
                f"{transaction.get('gross_target_amount', transaction['target_amount']):,.2f} {transaction['to_currency']}",
                table_cell_style,
            ),
            Paragraph(
                f"{transaction['target_amount']:,.2f} {transaction['to_currency']}",
                table_cell_style,
            ),
            Paragraph(f"{transaction['commission_pln']:,.2f} PLN", table_cell_style),
            Paragraph(transaction.get("promotion_name", "?").replace("_", " "), table_cell_style),
        ])

    col_widths = [58, 63, 84, 86, 74, 74, 58, 67]
    table = Table(rows, colWidths=col_widths, repeatRows=1)
    table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#16324f")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, 0), 8),
        ("FONTSIZE", (0, 1), (-1, -1), 7),
        ("LEADING", (0, 1), (-1, -1), 9),
        ("ALIGN", (2, 1), (6, -1), "RIGHT"),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("GRID", (0, 0), (-1, -1), 0.3, colors.HexColor("#bcccdc")),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [
            colors.white,
            colors.HexColor("#f7f9fc"),
        ]),
        ("TOPPADDING", (0, 0), (-1, -1), 6),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
    ]))
    elements.append(table)
    elements.append(Spacer(1, 16))

    closing_summary = Table([
        [
            Paragraph("Podsumowanie koncowe", box_title_style),
            "",
        ],
        [Paragraph("Liczba transakcji", box_label_style), Paragraph(str(len(client_txs)), box_value_style)],
        [Paragraph("Wolumen laczny", box_label_style), Paragraph(f"{total_pln:,.2f} PLN", box_value_style)],
        [Paragraph("Wolumen 30 dni", box_label_style), Paragraph(f"{volume_30d:,.2f} PLN", box_value_style)],
        [Paragraph("Laczna prowizja", box_label_style), Paragraph(f"{total_commission:,.2f} PLN", box_value_style)],
        [Paragraph("Kwoty netto razem", box_label_style), Paragraph(total_net_target, box_value_style)],
    ], colWidths=[140, 170])
    closing_summary.setStyle(TableStyle([
        ("SPAN", (0, 0), (-1, 0)),
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#dfe8f3")),
        ("BOX", (0, 0), (-1, -1), 0.6, colors.HexColor("#9fb3c8")),
        ("INNERGRID", (0, 1), (-1, -1), 0.3, colors.HexColor("#c9d5e1")),
        ("BACKGROUND", (0, 1), (-1, -1), colors.HexColor("#f8fbff")),
        ("TOPPADDING", (0, 0), (-1, -1), 7),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 7),
        ("LEFTPADDING", (0, 0), (-1, -1), 8),
        ("RIGHTPADDING", (0, 0), (-1, -1), 8),
    ]))
    elements.append(closing_summary)
    elements.append(Spacer(1, 14))

    footer = Table([
        [
            Paragraph("Raport ma forme pogladowa.", note_style)
        ]
    ], colWidths=[539])
    footer.setStyle(TableStyle([
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("TOPPADDING", (0, 0), (-1, -1), 10),
    ]))
    elements.append(footer)
    doc.build(elements)
    print(f"  PDF zapisany: {output_path}")