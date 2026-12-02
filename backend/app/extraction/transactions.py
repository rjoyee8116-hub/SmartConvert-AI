"""Conservative bank-statement line parser.

This parser intentionally sends ambiguous lines to review rather than guessing.
It is a starter parser; bank-specific layouts need validation and refinements.
"""
from __future__ import annotations

import re
from dataclasses import asdict, dataclass
from decimal import Decimal, InvalidOperation
from typing import Iterable

DATE_RE = re.compile(
    r"(?P<date>\b(?:\d{1,2}[/-]\d{1,2}[/-]\d{2,4}|\d{4}[/-]\d{1,2}[/-]\d{1,2})\b)"
)
AMOUNT_RE = re.compile(r"(?<!\w)(?:\(?-?\d[\d,]*\.\d{2}\)?)(?!\w)")


@dataclass
class Transaction:
    date: str
    description: str
    reference: str = ""
    debit: str = ""
    credit: str = ""
    balance: str = ""
    source_page: int | None = None
    review_required: bool = False
    review_reason: str = ""

    def to_dict(self):
        return asdict(self)


def _decimal(value: str) -> Decimal | None:
    cleaned = value.replace(",", "").replace("(", "-").replace(")", "")
    try:
        return Decimal(cleaned)
    except InvalidOperation:
        return None


def parse_statement_lines(lines: Iterable[str], page_number: int | None = None):
    """Parse obvious dated rows; preserve uncertain rows for human review."""
    transactions: list[Transaction] = []
    review: list[dict] = []
    for raw in lines:
        line = " ".join(raw.split()).strip()
        if not line:
            continue
        date_match = DATE_RE.search(line)
        if not date_match:
            # Headers, footers and continuation descriptions are not silently
            # promoted to transactions; keep non-empty content in raw data.
            continue

        tail = line[date_match.end():].strip(" :-|")
        amount_matches = list(AMOUNT_RE.finditer(tail))
        if not amount_matches:
            review.append({
                "source_page": page_number,
                "raw_text": line,
                "reason": "Dated row has no clearly detected amount",
            })
            continue

        values = [m.group(0) for m in amount_matches]
        description = tail[:amount_matches[0].start()].strip(" :-|")
        # Common statement layout: description, debit/credit amount, balance.
        # A single amount is not classified as debit or credit without context.
        if len(values) < 2:
            review.append({
                "source_page": page_number,
                "raw_text": line,
                "reason": "Only one amount found; debit/credit meaning is ambiguous",
            })
            continue

        balance = values[-1]
        movement_values = values[:-1]
        debit = ""
        credit = ""
        if len(movement_values) == 1:
            review.append({
                "source_page": page_number,
                "raw_text": line,
                "reason": "Amount direction cannot be inferred safely",
            })
            continue
        if len(movement_values) >= 2:
            first, second = movement_values[-2:]
            first_num, second_num = _decimal(first), _decimal(second)
            if first_num is not None and second_num is not None:
                if first_num == 0:
                    credit = second
                elif second_num == 0:
                    debit = first
                else:
                    review.append({
                        "source_page": page_number,
                        "raw_text": line,
                        "reason": "Both debit and credit appear populated",
                    })
                    continue

        transactions.append(Transaction(
            date=date_match.group("date"),
            description=description or "[Description not detected]",
            debit=debit,
            credit=credit,
            balance=balance,
            source_page=page_number,
        ))
    return transactions, review
