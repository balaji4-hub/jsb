# FinSight Repository Audit

Audit date: 2026-10-23  
Repository: `D:\jsb`  
Scope: read-only implementation audit plus this report. No application source or database records were changed.

## 1. Repository inventory

| Path | Current purpose |
|---|---|
| `app.py` | Streamlit application, page routing, data entry, dashboard, persistence and report downloads. It contains substantial UI and orchestration code in one compressed module. |
| `finsight/analytics.py` | Deterministic financial metrics, cash projection, rule-based anomalies and risk findings; includes INR formatting. |
| `finsight/ingestion.py` | CSV/Excel/PDF statement parser, normalization, row validation and duplicate fingerprints; optional Textract path. |
| `finsight/models.py` | SQLAlchemy entities for businesses, imports, transactions, invoices, repayments, risks, scenarios, analyses, assets, liabilities and audit events. |
| `finsight/db.py` | SQLite engine/session setup and idempotent table initialization with a small compatibility migration. |
| `finsight/simulator.py` | Deterministic baseline versus user-assumption cash projection. |
| `finsight/explain.py` | Optional Bedrock explanation with structured validation and local rule-based fallback. |
| `finsight/reporting.py` | PDF report generation. |
| `finsight/aws/adapters.py` | Optional AWS client/role setup and S3/SNS adapters. |
| `finsight/aws/__init__.py` | AWS package marker. |
| `finsight/services/` | Present but empty. |
| `index.html` | Standalone static page branded “FlowGuard”; it is not integrated with the Streamlit application and contains hard-coded sample figures and display-only CSV behavior. |
| `lambda_function.py` | Minimal placeholder handler; it does not run the FinSight analysis pipeline. |
| `openapi.yaml` | Short API scaffold for a single analysis route. No matching live REST API was found. |
| `template.yaml` | Minimal SAM/Lambda scaffold. It does not define the full API Gateway, storage, database, or security design in the target specification. |
| `run_finsight_aws.ps1` | PowerShell local/AWS launcher with identity and role preflight checks and Streamlit startup. |
| `requirements.txt` | Python dependency list for the current application. |
| `.env.example` | Placeholder environment configuration. |
| `.env` | Local configuration exists. Values were not printed or copied into this report. AWS is enabled; Textract is enabled; Bedrock is disabled; region is `ap-south-1`. |
| `.gitignore` | Excludes `.env`, local database files, virtual environments, uploads and generated report artifacts, among other local files. |
| `README.md` | Setup, usage, and AWS notes for the current prototype. Some statements are inconsistent with the current consent flow and AWS decision notes. |
| `docs/AWS_IMPLEMENTATION_DECISION.md` | AWS integration status/decision note. Parts of the account and verification status need updating against the current environment. |
| `data/sample-transactions.csv` | Small synthetic transaction sample. It is not a complete three-business demo dataset. |
| `tests/test_engine.py` | Unit tests for current analytics, ingestion, consent/AWS gating, and related engine behavior. |
| `finsight_local.db` | Existing SQLite database. It was inspected only for table names and row counts; no financial values were read or changed. |
| `reports/FinSight-demo-report.pdf` | Existing generated demo PDF artifact. |
| `reports/.gitkeep`, `uploads/.gitkeep` | Keep the corresponding directories present. |
| `.venv/`, `__pycache__/`, `.pytest_cache/` | Local runtime/cache artifacts, not product source. Recursive cache inspection encountered an access-denied entry. |

## 2. Verification performed

- **Tests:** From the project directory, with AWS EC2 metadata lookup disabled for the local test process, `python -m pytest tests -q` completed: **25 passed, 1 warning in 8.35s**. The warning is pytest being unable to write its cache under `D:\jsb\.pytest_cache` due to access denied. An initial invocation from the parent directory stalled during collection; rerunning from the repository root completed normally.
- **Application:** `http://localhost:8502/_stcore/health` returned **HTTP 200, `ok`**. The app is already running in this environment. `app.py` also passed Python syntax parsing.
- **Database:** SQLite initialization/data structure exists. Current table counts include one business and zero transactions, invoices, repayments, assets, liabilities, risks, scenarios, imports, and analysis runs? The observed count was **two analysis runs**; the other listed financial tables were empty. No row contents were exposed.
- **Git status:** Could not be checked because `git` is not installed or available on PATH in this environment.
- **Live AWS services:** Prior synthetic checks in this project session verified S3 role access and a put/head/delete round trip. Bedrock invocation was denied with an AWS `ValidationException`; Textract returned `SubscriptionRequiredException`. These are environment/service enablement limitations, not successful model or extraction runs. SNS delivery is disabled in the app configuration. The deployment template has not been deployed or verified end to end.

## 3. Target feature checklist

Legend: **DONE** = implemented and verified for the stated scope; **PARTIAL** = some functionality exists but target requirements remain; **MISSING** = not implemented.

| Requirement | Status | Audit finding |
|---|---|---|
| 4.1 Financial data ingestion | PARTIAL | CSV, Excel and PDF statement ingestion, preview/edit, validations, duplicate fingerprints, invoices and repayments via forms, and optional Textract are present. File ingestion is transaction-statement centric: invoices, bills/payables and expense ledgers do not have import workflows. PDF/Textract support depends on document structure/service access. Categorization is limited; batch provenance is partial. |
| 4.2 Unified database | PARTIAL | SQLite/SQLAlchemy persist core records with business IDs and indexes/relationships. No user authentication or enforced multi-business access boundary exists. Dedicated payables/expenses, health scores and loan assessments are absent. Migration support is limited to initialization and a small manual column migration. |
| 4.3 Financial calculation engine | PARTIAL | Deterministic cash, receipts/outflows, expenses, assets/liabilities/debt, receivables, overdue amounts and repayment-related metrics are calculated. DSO/aging, DPO, volatility, runway/burn, current/quick ratios, DSCR, EMI-to-income, customer concentration and broader cash-versus-revenue analysis are incomplete or absent. Operating profit is presented as a proxy. |
| 4.4 Explainable 0–100 health score | MISSING | No computed score, bands, component weights or score explanation in the Streamlit app. Static values in `index.html` are not computed and are not a valid implementation. |
| 4.5 30/60/90-day forecast and early warning | PARTIAL | Deterministic 30-day dated-record forecast and reserve-breach/risk rules exist; alerts are stored and deduplicated. There are no 60/90-day horizons, validated statistical forecast, customer-specific historical delay model, best/expected/worst bands, or complete scheduled expense/obligation ledger. |
| 4.6 Loan readiness | MISSING | No readiness score/verdict, safe loan amount/tenure/EMI math, or post-loan projection. |
| 4.7 AI explanations and Ask FinSight | PARTIAL | Optional Bedrock explanation uses a structured derived-data payload and schema validation with a fallback. The current environment denied Bedrock invocation, so live AI output is unverified. No conversational Q&A exists. Prompt versioning and explicit injection defenses need strengthening. |
| 4.8 REST API/OpenAPI | MISSING | There is no implemented FastAPI/Flask API. `openapi.yaml` is a scaffold and does not correspond to live endpoints. Lambda handler does not expose the requested API. |
| 4.9 Frontend/dashboard | PARTIAL | Streamlit provides working overview, import, records, simulator, alert/history, report, and settings pages. It lacks a business selector, score, loan card, receivables aging chart, three forecast bands, and AI chat. `index.html` is an unrelated stale static mock rather than the application frontend. |
| 4.10 Reports | PARTIAL | PDF and CSV downloads are generated. PDF content has coverage, metrics, warnings, forecast rows/summary, assumptions and limitations. Report history/files are not consistently persisted to `reports/`; no score or loan assessment is included. |
| 4.11 AWS deployment/integrations | PARTIAL | Optional AWS role/S3 integration exists and synthetic S3 object operations were verified. Bedrock and Textract calls currently fail due to service/account access; SNS is disabled. SAM/Lambda/API Gateway and the required pipeline are incomplete and have not been deployed end to end. |
| 4.12 Security and privacy | PARTIAL | Environment-based secrets, `.gitignore`, upload limits/type parsing, filename sanitization, per-file S3 consent, optional Bedrock consent, and role assumption are present. There is no app authentication or real multi-business authorization. The UI warns that it is not suitable for real financial records on a shared machine. S3 deletion is not part of local deletion; KMS-CMK and CloudTrail are not verified. `.env.example` and the app's environment-variable reads need a systematic sync audit. |
| 4.13 Tests and quality | PARTIAL | Current engine suite passes 25 tests. No API tests, loan math/score tests, or three-profile acceptance suite exists because those modules are missing. No fresh-environment install was verified. Test suite has a pytest cache permission warning. |
| 4.14 Documentation | PARTIAL | README and AWS implementation note exist. This audit is being added; architecture, scoring methodology, API, demo script, and pitch docs are missing. README/AWS status language needs reconciliation. |

## 4. Notable defects, risks, and inconsistencies

1. The UI and business logic are concentrated in a single, heavily compressed `app.py`, which makes review, maintenance, and error isolation difficult.
2. The standalone `index.html` presents fabricated static metrics under another product name and is not connected to FinSight's database or calculations. It should not be used as a demo frontend.
3. `.env` contains an apparent misspelling, `FINIGHT_DATABASE_URL`; current persistence is SQLite regardless, and environment variables must be reconciled against code and `.env.example` before deployment.
4. The current app uses one environment-selected business ID and has no authentication. It is a single-user local prototype, not a multi-tenant financial service.
5. Statement import catches broad row exceptions and counts rejected rows, but the final correction/import path can provide more precise rejection reasons and auditability. Invoice form validation and editing/reconciliation workflows are basic.
6. Historical metrics are derived from currently imported records; missing opening balance is handled explicitly, but several financial metrics are proxies and should be labeled consistently in every view/report.
7. AWS integrations must be described by actual evidence. S3 works for a synthetic operation; Bedrock and Textract currently do not. SAM deployment, SNS delivery, Aurora, Glue, Athena, SageMaker, Step Functions, EventBridge, QuickSight, KMS and CloudTrail are not demonstrated as operational.
8. README wording about automatic S3 archival conflicts with the app's per-file consent toggle. AWS status notes also need reconciliation with the currently configured account and successful S3 check.
9. Git is unavailable on PATH, so tracked/untracked status and repository history could not be inspected in this audit. `.gitignore` appears to exclude `.env` and local database files, but absence of secrets from Git history is therefore **not verified**.
10. Existing database was not backed up or migrated because this audit did not change schema or application data.

## 5. Prioritized implementation plan

### P0 — demo correctness and safety

- Replace the disconnected static mock with a coherent FinSight experience or remove it from the demo path; polish the current Streamlit app while preserving its persistence and calculations.
- Add computed, documented financial-health score and top-factor explanations.
- Add meaningful synthetic healthy, cash-starved and distressed MSME profiles, reproducible through a demo-data loader.
- Expand analytics and forecast/alerts so the “profitable but cash-starved” case reliably demonstrates the first reserve breach and evidence behind it.
- Add loan readiness and safe repayment simulation with explicit decision-support disclaimers.
- Make errors and import rejection reasons visible, strengthen upload/import provenance, and add integration-safe behavior for AWS-disabled/local mode.
- Add focused tests for profiles, scoring, forecast alerts and loan math; verify local app pages and report flow.

### P1 — completeness and operational hardening

- Add conversational Ask FinSight with strict derived-data-only context and deterministic fallback; keep provider limitations visible.
- Complete reports, saved analysis history, export, scenario comparison, and UI responsive/accessibility work.
- Add a real REST API only if needed for the deployment target; generate OpenAPI from that API and test contract parity.
- Add schema migrations and business-level authorization before exposing data to multiple users.
- Reconcile README, `.env.example`, AWS notes, and the deployment script; confirm `.env` and database are excluded from source control when Git becomes available.

### P2 — cloud deployment and advanced features

- Select a Lambda-compatible storage design (managed database or DynamoDB; local SQLite is not suitable for durable multi-instance Lambda storage) and implement SAM/API Gateway/IAM/S3 deployment.
- Re-test Bedrock/Textract only after account access and service subscription/permissions are corrected; add SNS only after delivery configuration and confirmation handling are in place.
- Evaluate 60/90-day scenarios, statistically validated forecasting, Glue/Athena/SageMaker/Step Functions/EventBridge/QuickSight/KMS/CloudTrail according to actual availability, cost and product need.

## 6. Recommended next phase

The codebase is runnable and has a passing engine test suite, but it does not yet meet the master prompt's demo definition of done. The next implementation phase should focus on a coherent product UI plus score, demo profiles, expanded analytics, loan readiness, and evidence-backed forecast alerts. Cloud deployment should follow after the data model and user-isolation approach are settled.


## 7. Corrective implementation after the audit

On 2026-10-23, after the audit summary, the user asked to correct the same-looking local website and continue the build. The following changes were made:

- Replaced the unrelated static FlowGuard mock in `index.html` with a FinSight-branded launcher page that links to the current local app at `http://localhost:8503`. The fabricated static metrics and fake CSV import behavior were removed.
- Refreshed Streamlit dashboard styling and added a rule-based 0–100 Financial Health Indicator with visible weights, component scores, and top score drags. It is explicitly labeled as a prototype indicator, not a credit score.
- Added a business workspace selector and three persistent synthetic demo businesses (healthy, profitable-but-cash-starved, and distressed). Demo records are inserted once and do not overwrite existing business data.
- Added tests for score bounds and explanation, missing cash handling, and demo profile risk outcomes.
- Verification after these changes: **31 tests passed**; `app.py` syntax check passed; new local app health returned **HTTP 200, `ok`** on port 8503. Pytest still reports the cache-directory access warning.

Remaining: demo scenarios and app pages should be exercised in an interactive browser; the broader loan-readiness, 60/90-day forecasts, API, security and AWS deployment requirements remain open as listed above.

### Additional UI and loan module update

- Changed Streamlit and the FinSight launcher page to a high-contrast dark theme with icon navigation, dark forecast charts, dark input controls and responsive spacing.
- Added a loan-readiness workspace with illustrative EMI, safe monthly capacity, a DSCR target, 90-day post-loan cash projection and action list. The estimate is rule-based and explicitly not an approval.
- Added loan affordability tests; removed an avoidable NumPy timedelta deprecation warning.
- The refreshed app remains available at `http://localhost:8503`.


### Interactive UI smoke verification

Streamlit `AppTest` ran the cash-starved synthetic business through the Loan readiness page: page title was `Loan readiness`, four loan metrics rendered, the expected `Not Ready` alert was present, and there were zero application exceptions. The live local server on port 8503 also returned HTTP 200.

Final post-update verification: 34 tests passed, one pytest cache permission warning; app.py syntax passed; live app at http://localhost:8503 returned HTTP 200.


### Uploaded bills correction

The importer now separates bank statements, customer invoices, and supplier bills. Text PDFs are scanned for clearly labeled invoice/bill number, dates, supplier and total values; extracted fields are editable before saving. If extraction is unavailable or ambiguous, a manual review form remains available. Supplier bills persist as payables and their due dates feed cash forecasts, What-If projections, reports, and supplier-pressure warnings. Added tests cover extraction, ambiguity, CSV records and forecast effects.

Latest bill-upload verification: 38 tests passed (one pytest cache permission warning); Import records page smoke check had zero application exceptions; payables table is initialized; http://localhost:8503 returned HTTP 200.


### Payable register and test walkthrough

- Added supplier payable aging (1-30, 31-60, 61-90, and 90+ days), open/overdue/due-soon totals, plus **Mark paid** and **Reopen** controls. Paid bills are removed from cash-flow projections and supplier-pressure warnings.
- Added `data/sample-supplier-bill.pdf` with synthetic data and `docs/TESTING.md` with reproducible PowerShell, expected extracted values, duplicate check, and mark-paid walkthrough.
- Financial data page smoke test rendered with zero app exceptions.

Final register verification: 41 tests passed (one pytest cache-directory permission warning); the synthetic supplier-bill PDF extracted all expected fields; the updated local app at http://localhost:8503 is responding with HTTP 200.


### Import continuity and explicit-open behavior

The import screen now stages the upload first. The user must click **Open and analyze file** before parsing or showing extracted fields. Upload bytes, selected document type, corrected bank-table preview, and bill/invoice draft fields are retained in Streamlit session state across navigation and business switching. A clear control discards the staged file/draft; a browser refresh or server restart ends that temporary upload session. Synthetic Streamlit smoke check: staged file showed no detail form; after Open the detail form appeared; after changing pages the same file name and edited supplier value returned, with zero app exceptions.


Upload continuity verification after implementation: the sample PDF stayed staged before Open; parsing/detail widgets were absent until the button was clicked; after changing Supplier / vendor, navigating to Overview and back preserved both the uploaded file name and edited value. Streamlit AppTest reported zero application exceptions. Automated suite: 41 passed (pytest cache permission warning only). Live site restarted and healthy at localhost:8503.


### Guided onboarding and isolated import sections (2026-10-23)

- Added a first-run, one-question-at-a-time profile flow for the owner title/name, business name/type, verified opening-cash choice, and minimum reserve. The answers persist to the business record. After the name step the greeting uses the selected title and name; completing setup directs the user to Import records. Unknown opening cash remains unset.
- Split uploads into Bank Statements, Customer Invoices, and Supplier Bills tabs with independent per-business/per-section upload keys and retained draft state. Files are staged until the user selects **Open and analyze file**; each section has its own clear action. Files/drafts remain available through in-app navigation in the active browser session.
- Updated README and the PowerShell testing guide with the guided setup and file-isolation walkthrough.
- Verification: pytest **41 passed** (pytest cache permission warning only); Streamlit AppTest completed onboarding with a personalized `Ms. Test Owner` greeting, reached Import records, and reported zero app exceptions. A separate import-page smoke run rendered three uploaders with zero app exceptions. Live health endpoint on port 8503 returned HTTP 200.
