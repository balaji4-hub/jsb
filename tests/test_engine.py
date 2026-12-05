from datetime import date, timedelta
import pandas as pd
from finsight.analytics import metrics, forecast, anomalies, rupees
from finsight.ingestion import parse_upload

def test_unknown_opening_cash_stays_incomplete():
    frame=pd.DataFrame(columns=["txn_date","signed_amount","category","description"])
    result=metrics(frame,date.today(),date.today(),None)
    assert result["available_cash"] is None and not result["cash_complete"]

def test_cash_balance_uses_signed_transactions():
    frame=pd.DataFrame([{"txn_date":date.today(),"signed_amount":1000,"category":"sales","description":"sale"},{"txn_date":date.today(),"signed_amount":-300,"category":"rent","description":"rent"}])
    result=metrics(frame,date.today(),date.today(),5000)
    assert result["available_cash"]==5700 and result["net_cash_flow"]==700

def test_forecast_rolls_cash_forward():
    start=date.today()
    frame=pd.DataFrame([{"txn_date":start+timedelta(days=1),"signed_amount":250,"category":"sales","description":"receipt"}])
    result=forecast(frame,1000,start,3)
    assert result.closing_cash.tolist()==[1000,1250,1250]

def test_duplicate_anomaly_is_review_signal():
    frame=pd.DataFrame([{"txn_date":date.today(),"signed_amount":-10,"description":"same"},{"txn_date":date.today(),"signed_amount":-10,"description":"same"}])
    found=anomalies(frame)
    assert len(found)==2 and all("may be a duplicate" in f["explanation"] for f in found)

def test_import_records_invalid_rows_with_reason():
    data=b"date,amount,description\n2026-01-01,100,sale\nnot-a-date,bad,broken\n"
    frame=parse_upload("sample.csv",data)
    assert len(frame)==2 and frame.rejection_reason.iloc[0]==""
    assert "Invalid or missing date" in frame.rejection_reason.iloc[1]
    assert "Invalid or missing amount" in frame.rejection_reason.iloc[1]

def test_indian_currency_format():
    assert rupees(1234567)=="₹12,34,567"

def test_repayment_warning_uses_post_payment_cash():
    from finsight.analytics import risks
    due=date.today()+timedelta(days=2)
    projected=pd.DataFrame([{"date":due,"opening_cash":6000.0,"inflows":0.0,"outflows":3000.0,"closing_cash":3000.0,"items":"scheduled repayment"}])
    repayments=pd.DataFrame([{"amount":3000.0,"due_date":due,"label":"Term loan EMI"}])
    found=risks(projected,5000,None,repayments)
    assert any(item["category"]=="Repayment risk" for item in found)

def test_period_cash_carries_transactions_before_period():
    start=date.today()-timedelta(days=3)
    end=date.today()
    frame=pd.DataFrame([
        {"txn_date":start-timedelta(days=2),"signed_amount":1200,"category":"sales","description":"older receipt"},
        {"txn_date":start+timedelta(days=1),"signed_amount":-200,"category":"rent","description":"period expense"},
    ])
    result=metrics(frame,start,end,5000)
    assert result["available_cash"]==6000
    assert result["cash_received"]==0

def test_structured_pdf_table_import():
    from io import BytesIO
    from reportlab.pdfgen import canvas
    buffer=BytesIO()
    pdf=canvas.Canvas(buffer)
    pdf.drawString(40,780,"Date,Amount,Description")
    pdf.drawString(40,760,"2026-10-20,1250,Customer receipt")
    pdf.save()
    parsed=parse_upload("statement.pdf",buffer.getvalue())
    assert len(parsed)==1
    assert parsed.iloc[0].signed_amount==1250
    assert parsed.iloc[0].description=="Customer receipt"

def test_report_has_summary_and_sources():
    from pypdf import PdfReader
    from io import BytesIO
    from finsight.reporting import build_pdf_report
    payload={"business":"Synthetic business","period_start":"2026-10-01","period_end":"2026-10-31",
      "metrics":{"available_cash":12000,"cash_received":5000,"cash_outflows":2000,"operating_expenses_paid":1800,
      "operating_profit_proxy":3200,"net_cash_flow":3000,"receivables":4000,"overdue_receivables":0,
      "upcoming_repayments_30d":1000,"total_assets":20000,"total_liabilities":8000,"cash_complete":True},
      "coverage":{"transaction_count":3,"transaction_range":"2026-10-01 to 2026-10-20","invoice_count":1,"repayment_count":1,"asset_count":1,"liability_count":1},
      "forecast_summary":{"minimum_cash":9000,"first_reserve_breach":None},"warnings":[],
      "assumptions":["Projection is deterministic."],"limitations":["Decision support only."]}
    pdf=build_pdf_report(payload)
    text=" ".join(p.extract_text() or "" for p in PdfReader(BytesIO(pdf)).pages)
    assert "Source data coverage" in text
    assert "30-day cash-flow outlook" in text

def test_invoice_reference_mismatch_is_traceable():
    from finsight.analytics import anomalies
    txn=pd.DataFrame([{"txn_date":date.today(),"signed_amount":2500,"description":"Payment INV-778","reference":"INV-778"}])
    invoice=pd.DataFrame([{"id":"inv-1","amount":2500,"due_date":date.today(),"status":"unpaid","reference":"INV-778"}])
    found=anomalies(txn,invoice)
    assert any(item["id"]=="invoice-inv-1" for item in found)

def test_receivables_concentration_warning():
    from finsight.analytics import risks
    invoices=pd.DataFrame([{"customer":"Anchor Buyer","amount":80000,"due_date":date.today()+timedelta(days=8),"status":"unpaid","reference":"A1"},{"customer":"Other","amount":20000,"due_date":date.today()+timedelta(days=8),"status":"unpaid","reference":"B1"}])
    found=risks(pd.DataFrame(),10000,invoices)
    assert any(item["category"]=="Receivables concentration" for item in found)

def test_rising_expenses_warning_requires_material_increase():
    from finsight.analytics import risks
    today=date.today()
    txns=pd.DataFrame([{"txn_date":today-timedelta(days=35),"signed_amount":-12000},{"txn_date":today-timedelta(days=8),"signed_amount":-28000}])
    found=risks(pd.DataFrame(),0,None,None,txns)
    assert any(item["category"]=="Rising expenses" for item in found)


def test_simulator_starts_after_current_cash_snapshot_day():
    from finsight.simulator import simulate
    today = date.today()
    txns = pd.DataFrame([
        {"txn_date": today, "signed_amount": 500, "description": "already included in cash"},
        {"txn_date": today + timedelta(days=1), "signed_amount": -200, "description": "tomorrow expense"},
    ])
    result = simulate(txns, 1500, today, None, None, 0)
    assert result["baseline"].iloc[0].date == today + timedelta(days=1)
    assert result["baseline"].iloc[0].closing_cash == 1300

def test_textract_flag_cannot_call_aws_when_local_mode_is_default(monkeypatch):
    from io import BytesIO
    import pytest
    from reportlab.pdfgen import canvas
    from finsight import ingestion
    buffer = BytesIO()
    pdf = canvas.Canvas(buffer)
    pdf.drawString(40, 780, "Date,Amount,Description")
    pdf.drawString(40, 760, "2026-10-20,1250,Customer receipt")
    pdf.save()
    monkeypatch.setenv("FINSIGHT_TEXTRACT_ENABLED", "true")
    monkeypatch.setenv("FINSIGHT_ENABLE_AWS", "false")
    monkeypatch.setattr(ingestion, "_textract_tables", lambda _: pytest.fail("AWS Textract must stay disabled"))
    parsed = ingestion.parse_upload("statement.pdf", buffer.getvalue())
    assert len(parsed) == 1 and parsed.iloc[0].signed_amount == 1250


def test_forecast_reconciles_statement_receipt_against_unpaid_invoice():
    start = date.today() + timedelta(days=1)
    txns = pd.DataFrame([{"txn_date": start - timedelta(days=1), "signed_amount": 2500, "description": "INV-42 part payment", "reference": "INV-42"}])
    invoices = pd.DataFrame([{"amount": 5000, "due_date": start + timedelta(days=1), "expected_date": None, "status": "unpaid", "reference": "INV-42"}])
    result = forecast(txns, 10000, start, 3, invoices)
    assert result.inflows.sum() == 2500

def test_forecast_ignores_settled_repayments_and_expense_growth_does_not_scale_debt():
    start = date.today() + timedelta(days=1)
    txns = pd.DataFrame([
        {"txn_date": start, "signed_amount": -100, "category": "rent", "description": "Rent"},
        {"txn_date": start, "signed_amount": -1000, "category": "loan repayment", "description": "EMI"},
    ])
    repayments = pd.DataFrame([{"amount": 400, "due_date": start, "status": "paid", "label": "Settled EMI"}])
    result = forecast(txns, 5000, start, 1, repayments=repayments, expense_growth_pct=50)
    assert result.outflows.iloc[0] == 1150

def test_anomalies_flag_a_material_revenue_drop():
    today = date.today()
    txns = pd.DataFrame([
        {"id": "old-revenue", "txn_date": today-timedelta(days=40), "signed_amount": 20000, "description": "Prior receipt"},
        {"id": "recent-revenue", "txn_date": today-timedelta(days=5), "signed_amount": 5000, "description": "Recent receipt"},
    ])
    found = anomalies(txns)
    alert = next(item for item in found if item["id"] == "revenue-drop-30d")
    assert alert["observed"] == 5000 and alert["baseline"] == 20000
    assert alert["review_status"] == "Needs review"

def test_anomalies_flag_a_transaction_frequency_spike():
    today = date.today()
    rows = [{"id": f"old-{i}", "txn_date": today-timedelta(days=45), "signed_amount": 100, "description": f"Old {i}"} for i in range(10)]
    rows += [{"id": f"new-{i}", "txn_date": today-timedelta(days=10), "signed_amount": 100, "description": f"New {i}"} for i in range(20)]
    found = anomalies(pd.DataFrame(rows))
    alert = next(item for item in found if item["id"] == "frequency-spike-30d")
    assert alert["observed"] == 20 and alert["baseline"] == 10


def test_import_supports_separate_debit_credit_columns_and_rupee_amounts():
    data = 'Date,Debit Amount,Credit Amount,Description\n2026-10-21,"1,200.00",,Supplier payment\n2026-10-22,,"\u20b92,500.00",Customer receipt\n'.encode("utf-8")
    parsed = parse_upload("bank.csv", data)
    assert parsed.signed_amount.tolist() == [-1200.0, 2500.0]

def test_financial_metrics_separate_debt_from_other_liabilities():
    frame = pd.DataFrame(columns=["txn_date", "signed_amount", "category", "description"])
    result = metrics(frame, date.today(), date.today(), 1000, assets=50000, liabilities=80000, outstanding_debt=30000)
    assert result["total_liabilities"] == 80000
    assert result["outstanding_debt"] == 30000


def test_aws_client_refuses_direct_credentials_without_role(monkeypatch):
    import pytest
    from finsight.aws.adapters import aws_client
    monkeypatch.setenv("FINSIGHT_ENABLE_AWS", "true")
    monkeypatch.delenv("FINSIGHT_AWS_ROLE_ARN", raising=False)
    with pytest.raises(RuntimeError, match="role is required"):
        aws_client("s3")


def test_bedrock_explanation_requires_business_consent(monkeypatch):
    import pytest
    from finsight.explain import explain
    from finsight.aws import adapters
    monkeypatch.setenv("FINSIGHT_ENABLE_AWS", "true")
    monkeypatch.setenv("FINSIGHT_BEDROCK_ENABLED", "true")
    monkeypatch.setattr(adapters, "aws_client", lambda *args, **kwargs: pytest.fail("Bedrock called without business consent"))
    result, provider = explain({"category": "Liquidity", "explanation": "Cash warning"}, {}, {}, allow_external=False)
    assert provider == "rules" and result.summary == "Cash warning"

def test_bedrock_explanation_sends_derived_fields_only_when_consented(monkeypatch):
    import json
    from finsight.explain import explain
    from finsight.aws import adapters
    monkeypatch.setenv("FINSIGHT_ENABLE_AWS", "true")
    monkeypatch.setenv("FINSIGHT_BEDROCK_ENABLED", "true")
    monkeypatch.setenv("FINSIGHT_BEDROCK_MODEL_ID", "test-model")
    captured = {}
    class FakeBedrock:
        def converse(self, **kwargs):
            captured["request"] = kwargs
            body = {"summary":"Liquidity warning","why":"Projected cash is below reserve.","evidence":["Category: Liquidity"],"impact":"Potential shortfall.","next_steps":["Review receipts."],"assumptions":["Deterministic forecast."]}
            return {"output":{"message":{"content":[{"text":json.dumps(body)}]}}}
    monkeypatch.setattr(adapters, "aws_client", lambda *args, **kwargs: FakeBedrock())
    event = {"category":"Liquidity","severity":"High","date":"2026-10-24","amount":12000,"evidence":"INV-SECRET","explanation":"Private Customer Ltd. may be late","action":"Review receipts."}
    result, provider = explain(event,{"available_cash":12000,"customer_name":"Private Customer Ltd."},{"minimum_cash":8000},allow_external=True)
    request_text=captured["request"]["messages"][0]["content"][0]["text"]
    assert provider == "bedrock" and result.summary == "Liquidity warning"
    assert "INV-SECRET" not in request_text and "Private Customer Ltd." not in request_text


def test_textract_subscription_error_is_actionable(monkeypatch):
    from io import BytesIO
    import pytest
    from botocore.exceptions import ClientError
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import letter
    from reportlab.platypus import SimpleDocTemplate, Table, TableStyle
    from finsight import ingestion
    from finsight.aws import adapters
    class FakeTextract:
        def analyze_document(self, **kwargs):
            raise ClientError({"Error":{"Code":"SubscriptionRequiredException","Message":"service not active"}},"AnalyzeDocument")
    monkeypatch.setenv("FINSIGHT_ENABLE_AWS","true")
    monkeypatch.setenv("FINSIGHT_TEXTRACT_ENABLED","true")
    monkeypatch.setattr(adapters,"aws_client",lambda *args,**kwargs:FakeTextract())
    buffer=BytesIO();doc=SimpleDocTemplate(buffer,pagesize=letter);table=Table([["Date","Amount"],["2026-10-24","1250"]]);table.setStyle(TableStyle([("GRID",(0,0),(-1,-1),1,colors.black)]));doc.build([table])
    with pytest.raises(ValueError,match="not activated for this AWS account"):
        ingestion.parse_upload("statement.pdf",buffer.getvalue(),allow_remote_processing=True)
