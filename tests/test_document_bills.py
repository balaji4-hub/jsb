from datetime import date, timedelta
import pandas as pd
from finsight.ingestion import _extract_document_fields, parse_document_fields
from finsight.analytics import forecast, risks


def test_extracts_labeled_supplier_bill_fields_from_pdf_text():
    fields=_extract_document_fields(
        "Acme Industrial Supplies\nInvoice No: INV-42\nInvoice Date: 01/10/2026\n"
        "Due Date: 31/10/2026\nGrand Total: \u20b912,345.00"
    )
    assert fields["supplier"]=="Acme Industrial Supplies"
    assert fields["reference"]=="INV-42"
    assert fields["bill_date"]==date(2026,10,1)
    assert fields["due_date"]==date(2026,10,31)
    assert fields["amount"]==12345.0
    assert not fields["amount_ambiguous"]


def test_conflicting_labeled_bill_totals_are_not_guessed():
    fields=_extract_document_fields("Amount Due: 1000\nGrand Total: 1200")
    assert fields["amount"] is None
    assert fields["amount_ambiguous"]


def test_csv_bill_fields_are_readable_for_manual_review():
    fields=parse_document_fields("bill.csv",b"supplier,invoice number,bill date,due date,amount\nAcme,INV-7,2026-10-01,2026-10-31,2500.00\n")
    assert fields["supplier"]=="Acme"
    assert fields["reference"]=="INV-7"
    assert fields["amount"]==2500.0
    assert fields["due_date"]==date(2026,10,31)


def test_supplier_payable_is_counted_in_forecast_and_can_trigger_warning():
    today=date.today(); due=today+timedelta(days=2)
    payables=pd.DataFrame([{"supplier":"Acme","amount":20000.0,"due_date":due,"status":"unpaid","reference":"B-1"}])
    projection=forecast(pd.DataFrame(),50000,today+timedelta(days=1),3,payables=payables)
    assert projection.iloc[1].closing_cash==30000
    assert "scheduled supplier bill" in projection.iloc[1]["items"]
    warnings=risks(projection,40000,payables=payables)
    assert any(item["category"]=="Supplier payment pressure" for item in warnings)


def test_paid_supplier_bill_is_excluded_from_forecast():
    today=date.today();due=today+timedelta(days=2)
    payables=pd.DataFrame([{"supplier":"Acme","amount":20000.0,"due_date":due,"status":"paid","reference":"B-1"}])
    projection=forecast(pd.DataFrame(),50000,today+timedelta(days=1),3,payables=payables)
    assert projection.iloc[1].closing_cash==50000
