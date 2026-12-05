# FinSight - MSME financial health and cash-flow early warning

A Streamlit application with SQLite persistence, CSV/Excel/PDF transaction ingestion, correction preview, customer invoices, loan repayments, assets and liabilities, cash metrics, a deterministic 30-day forecast, reviewable risk alerts, a saved What-If simulator, and financial reports. AWS integrations are disabled by default; this local build requires no AWS account, credentials, or network access to AWS.

## Run locally

The target runtime is Python 3.11. The current development machine only had Python 3.13; a ready virtual environment is in this project.

1. Open PowerShell in D:\jsb.
2. Activate the existing environment: .\.venv\Scripts\Activate.ps1
3. Start the app: streamlit run app.py

For a fresh Python 3.11 environment, create .venv with `py -3.11 -m venv .venv`, activate it, then run `python -m pip install -r requirements.txt`. The dashboard now includes dark icon navigation, a transparent weighted health indicator, a business selector with three synthetic demo profiles, and a loan-readiness simulator. To open the currently running refreshed app, visit `http://localhost:8503`; from PowerShell, start a new instance with `streamlit run app.py --server.port 8503`. Copy .env.example to .env only if configuring integrations. The verified optional AWS path is `run_finsight_aws.ps1`; it checks the account and assumes `FinSightAppAccess`. Add `-EnableBedrock` to enable Nova Lite; the business must also consent in Settings. Add `-EnableTextract` to enable PDF processing, which asks for consent per file. The regular `streamlit run app.py` path remains AWS-off.

Local SQLite records are stored in finsight_local.db and excluded from Git. The app starts without an opening cash value. Enter a verified opening cash balance in Settings; the application treats it as the balance at the start of imported transaction history. There is no authentication; use synthetic data or a trusted local machine only.

## First-time setup and separate uploads

A new business profile starts with a guided welcome flow. FinSight asks one question per screen, personalizes the greeting with the selected title and name, and saves the business profile and forecast assumptions before opening **Import records**. A verified opening cash balance is optional; if it is unknown, choose to add it later rather than entering an estimate.

Import records has independent **Bank Statements**, **Customer Invoices**, and **Supplier Bills** tabs. A selected file is staged only in its chosen section and stays there while navigating within the same browser session. It is not analyzed until **Open and analyze file** is selected. Each section has its own clear action.

## Import and analysis behavior

CSV, XLSX, XLS, and PDF transaction statements need recognizable date and amount columns; separate debit/credit columns and common bank aliases are supported. Dates and signed amounts are normalized. An editable preview allows correction; invalid rows are counted and rejected, repeated files are blocked, and matching transaction fingerprints are skipped. Customer invoices and supplier bills can be uploaded as CSV/XLSX or a text PDF; extracted bill fields are editable before saving, and supplier due dates enter forecasts. Repayments, assets, and liabilities also have entry forms. Original files are stored in the configured S3 bucket only after the user checks the per-file consent box; otherwise structured records and source filenames are stored locally.

Text PDFs with a clear table and date/amount header can be parsed locally. For other table layouts, set FINSIGHT_TEXTRACT_ENABLED=true and configure AWS access. Synchronous Textract is limited to PDFs up to 5 MB here. Ambiguous layouts are rejected with an explanation rather than guessed.

Cash received is not accounting revenue. Operating profit is a cash-based proxy, not accrual accounting. Assets and liabilities are manually entered; total liabilities and debt are reported separately. Cross-source reconciliation, principal/interest accounting, and full accounting-grade revenue reporting remain future work.

Forecasting is a deterministic projection from dated transactions, unpaid invoice expected/due dates, scheduled repayments, and user assumptions. It is not a trained ML model. Warnings cover cash-reserve breaches, repayment headroom, overdue invoices, receivables concentration, rising outflows, and review signals such as duplicate transactions or unpaid invoice/payment reference mismatches. Scenario inputs do not modify baseline transactions.

## Reports and data controls

The Reports page exports a period-filtered transactions CSV and a PDF summary with metrics, source coverage, forecast summary, warnings, assumptions, and limitations. The 30-day forecast starts tomorrow because the available cash balance already includes transactions through today. The daily forecast remains visible in the app but is not reproduced as a full PDF chart. reports/FinSight-demo-report.pdf is a synthetic example.

Settings includes a business-ID confirmation control to delete local financial records. The business profile and audit trail remain. Source objects already in S3 are not removed by this local control and need separate deletion.

## AWS integration status

- S3: verified in account 067442118625 using `FinSightAppAccess`; the existing Mumbai bucket blocks public access and applies S3-managed AES256 encryption. A synthetic write/read/delete test passed. Original files upload only after per-file consent. No KMS customer-managed key was created.
- Bedrock: optional structured explanation with Pydantic validation, numeric evidence checking, and rule-based fallback. Nova Lite is listed in Mumbai. Invocation is available only with `-EnableBedrock`, a business consent saved in Settings, and a role permission; model invocation has not yet been verified.
- Textract: optional PDF import path assumes `FinSightAppAccess` and asks for consent per file. A synthetic request returned `SubscriptionRequiredException`; AWS must activate/verify Textract for this account before it can run. Local text-based PDF parsing remains available.
- SNS: a FinSight topic exists, but publishing remains disabled; no messages were sent and no subscription was inspected.
- Lambda: event handler scaffold only; no deployed processing worker.
- API Gateway: OpenAPI route sketch only, not deployed or connected.
- Aurora, Glue, Athena, AppFlow, SageMaker, Forecast, Step Functions, EventBridge, QuickSight, IAM Identity Center, and CloudTrail: planned only; no operational integration claimed.

AWS calls are guarded by FINSIGHT_ENABLE_AWS=false by default. The optional launcher uses the local `finsight-user` profile only to assume `FinSightAppAccess`; no access keys are stored in the project. Textract, Bedrock, and SNS remain disabled by default.

## Verification and limitations

Run the suite with python -m pytest -q. The current tests cover cash calculations, score weighting, synthetic profile outcomes, loan math/readiness, period carry-forward, missing opening balance, forecast roll-forward, risk rules, CSV/PDF imports, PDF report content, and Indian currency formatting.

The local prototype has no authentication or production tenant isolation. The dashboard includes a transparent internal prototype health indicator and a rule-based loan-affordability estimate; neither is a validated credit score, default probability, lender decision, or statistically validated forecast. Notifications are in-app; SNS is optional and unverified. Recommendations are decision support, not professional financial advice. The standalone `index.html` is a FinSight-branded launch page; the interactive product is the Streamlit app.

Before production, add authentication, tested tenant isolation, database migrations, a deployed authorized API, a worker-backed Lambda, S3 lifecycle and deletion workflows, Aurora TLS/backups, IAM/KMS policies, CloudTrail, retention controls, monitoring, and a security review. FINSIGHT_DATABASE_URL can point to a compatible relational database after migration and TLS setup.
AWS architecture decisions are documented in docs/AWS_IMPLEMENTATION_DECISION.md. Recommended initial cloud Region is ap-south-1 (Mumbai); the current project remains local-first until a limited AWS role/profile is configured. Amazon Forecast is excluded for new customer accounts based on current AWS documentation.


Supplier-bill test steps and expected sample values are in [docs/TESTING.md](docs/TESTING.md). The sample supplier-bill PDF contains synthetic data.


Imports are staged before processing. Click **Open and analyze file** when ready; uploaded bytes and draft edits remain available while switching app pages in the same browser session.
