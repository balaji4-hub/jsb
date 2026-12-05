# FinSight Testing Guide

## Automated checks

Run from PowerShell:

```powershell
Set-Location D:\jsb
$env:AWS_EC2_METADATA_DISABLED = "true"
.\.venv\Scripts\python.exe -m pytest tests -q
```

Expected result: all tests pass. The current environment may show a pytest cache warning because it cannot write under `.pytest_cache`; this does not affect test results.

## Welcome and upload-isolation walkthrough

1. Start FinSight and open `http://localhost:8503`. On a business profile that has not completed setup, FinSight opens **Get started** first.
2. Answer the highlighted question and press **Continue**. Use **Back** to change a previous answer. After entering your name, the next step greets you using the selected title (Mr./Ms.). Each step displays one question.
3. Complete the business name, business type, opening-cash choice, and minimum reserve. Choose **I?ll add it later** if you do not have a verified cash balance; FinSight does not invent one.
4. FinSight saves the profile and takes you to **Import records**. The bank statement, customer invoice, and supplier bill uploaders are in separate tabs.
5. Choose a file in one tab. It should say **File staged only**. No parsing or record creation happens until you click **Open and analyze file**.
6. Open another import tab. Its uploader should be empty and must not show the first tab?s file. Return to the original tab: the staged filename and any reviewed field edits remain during navigation in the same browser session.
7. Use **Clear this file and draft** to discard only that section?s staged file and edited draft. The other upload tabs remain independent.

## End-to-end supplier bill test

The repository includes `data\sample-supplier-bill.pdf`. It contains fictional data only and should be used for this test instead of a real supplier document.

1. Open [http://localhost:8503](http://localhost:8503). If the server is stopped, from PowerShell run:

   ```powershell
   Set-Location D:\jsb
   .\.venv\Scripts\streamlit.exe run app.py --server.port 8503
   ```

2. In the left sidebar, choose the **Healthy Retail Co.** synthetic business profile.
3. Open **Import records** and set **Record type** to **Supplier bill**.
4. Upload `D:\jsb\data\sample-supplier-bill.pdf`. The app should only stage the file at this point; it should not show extracted fields or create a record yet.
5. Click **Open and analyze file**. Check the extracted candidate fields before saving. Expected values:

   - Supplier: Acme Demo Supplies
   - Bill number: DEMO-BILL-2026-014
   - Bill date: 20 October 2026
   - Due date: 6 November 2026
   - Amount: ₹18,750

6. Change a field, such as Supplier / vendor, then click the **Overview** icon and return to **Import records**. The retained file name and edited value should still be present.
7. Click **Save supplier bill**. The page should confirm that it is saved and included in the forecast.
8. Open **Financial data**. The bill register should show the supplier, reference, amount, due date and **Open** status. Click **Mark paid** and confirm the status changes to **Paid**.
9. Return to **Overview**. Open-bill totals should no longer include the paid item, and its due date should no longer be forecast as an outflow. The in-app activity log records the status change.
10. To check duplicate prevention, return to **Import records** and upload the same sample bill again for the same business. The app should report that the file was already imported rather than create a second payable.

## What to do if a real bill does not auto-read

Choose **Supplier bill** before uploading it. FinSight extracts clearly labeled fields from text-based PDFs and lets you review/correct them. If the PDF is scanned, protected, or has an ambiguous total, the app shows a warning and leaves the amount and dates editable for manual entry. Do not accept an extracted amount without comparing it with the document.

The uploaded file and unsaved field edits are retained in the active Streamlit browser session while navigating between pages or business profiles. Use **Clear retained file and draft** when you want to discard them. A browser refresh or server restart ends that temporary upload session, so select the file again if needed.

Supplier bills are processed locally in this flow. The source PDF is not uploaded to S3 by the supplier-bill importer. The app stores the supplier, bill number, dates, amount, file name and a duplicate fingerprint in local SQLite. A paid status excludes the bill from future forecast outflows; reopening restores it as an unpaid obligation.
