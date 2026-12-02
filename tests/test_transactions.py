from backend.app.extraction.transactions import parse_statement_lines


def test_ambiguous_single_amount_goes_to_review():
    rows, review = parse_statement_lines(["01/02/2026 ATM CASH 500.00"], page_number=1)
    assert rows == []
    assert len(review) == 1
    assert "ambiguous" in review[0]["reason"]


def test_row_with_zero_debit_and_credit_amount_is_classified():
    rows, review = parse_statement_lines(
        ["01/02/2026 SALARY 0.00 25000.00 30000.00"], page_number=2
    )
    assert review == []
    assert len(rows) == 1
    assert rows[0].credit == "25000.00"
    assert rows[0].balance == "30000.00"
    assert rows[0].source_page == 2
