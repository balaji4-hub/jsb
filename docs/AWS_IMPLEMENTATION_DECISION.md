# FinSight AWS Architecture Decision

Decision status: Recommended architecture. AWS calls remain unverified because no AWS CLI or project AWS profile is configured in this environment.

## Decision summary

Keep the current Streamlit and SQLite application as the working local MVP. For an initial AWS-backed pilot in India, use ap-south-1 (Mumbai) as the primary region and add services in this order:

1. Private S3 document storage, encrypted with a customer-managed KMS key, with explicit retention and deletion rules.
2. Textract for supported statement PDFs. Use synchronous AnalyzeDocument only for small uploads; build an S3-backed asynchronous workflow before supporting larger documents.
3. Bedrock for optional explanations of computed findings. Send only the minimum necessary derived metrics and evidence, never credentials or raw statements; obtain user consent before external model processing.
4. SNS email alerts only after the business explicitly opts in and a destination subscription is confirmed.

The AWS account ID supplied by the owner is an account locator only; it does not grant access. Do not put passwords, root credentials, access keys, or OTPs in the project or chat.

## Why Mumbai

AWS lists service endpoints in ap-south-1 for S3, Textract, SNS, AppFlow, and the Bedrock runtime endpoint. Bedrock model availability is model-specific and must be checked for the chosen model and account before enabling it. A runtime endpoint being available does not guarantee that a particular foundation model is enabled.

For financial records, prefer an in-region Bedrock model invocation when available. Do not use cross-region inference until the business has approved the relevant data-processing geography and routing behavior.

## Service decisions

| Service | Decision | Reason and activation condition |
|---|---|---|
| S3 | First cloud integration | Store original uploads under a business/import prefix in a private bucket. Require block-public-access, bucket-owner-enforced ownership, TLS, encryption, KMS key policy, access logging, and a documented lifecycle/deletion policy. Do not enable until an IAM role and bucket are configured. |
| KMS | Required for cloud documents | Use a customer-managed key for the S3 bucket and define key administrators separately from application users. The current adapter supports a configured key but has not been exercised against AWS. |
| Textract | Enable for supported PDFs | The importer can call AnalyzeDocument when configured. Mumbai is listed as a Textract Region. This implementation is synchronous and capped at 5 MB; larger files need S3 plus asynchronous Textract and a job-status workflow. |
| Bedrock | Optional, behind a feature flag | Explain a finding after deterministic code computes it. Keep the rule-based fallback as the default. Use an approved model available in the chosen Region, minimize prompt data, validate structured output, and avoid logging sensitive prompts. |
| SNS | Optional email alerts | Send only deduplicated, newly detected warnings after explicit opt-in. Persist the provider result and do not claim delivery without a successful AWS response. SMS is out of scope for the first pilot. |
| AppFlow | Defer | Add only after selecting a real supported accounting/bank source and confirming its connector, consent, refresh, and residency requirements. Manual CSV/Excel remains the initial ingestion path. |
| Lambda + API Gateway | Defer to cloud deployment | The current Lambda file is a scaffold, not a processing worker. Add authenticated API routes and a real event worker as one deployment slice, not isolated placeholders. |
| Step Functions + EventBridge | Defer with worker deployment | Use them only when S3/Textract processing or scheduled risk analysis is deployed. Local Streamlit reruns are not a substitute for a durable cloud workflow. |
| Aurora | Defer until multi-user pilot | SQLite is appropriate for local demonstration. Move to Aurora only with migrations, TLS, backups, tested tenant isolation, and a retention/deletion process. |
| Glue + Athena + QuickSight | Defer until analytics volume exists | They add catalog, query, and BI operations without improving the first local cash-flow warning workflow. Revisit when there are governed S3 datasets and an analyst use case. |
| SageMaker | Defer | Keep the transparent deterministic forecast. Add a model only after sufficient representative history, a time-based evaluation set, documented error metrics, monitoring, and a clear fallback. |
| Amazon Forecast | Do not select for a new account | AWS states that Amazon Forecast is no longer available to new customers; existing customers may continue using it. Keep it out of the architecture unless the account is already entitled to the service. |
| IAM Identity Center | For AWS operators only | Use workforce SSO to manage developer/operator AWS access. It does not itself authenticate MSME users in the Streamlit app. |
| CloudTrail | Required for AWS deployment | Enable AWS API audit logging in the deployed environment. Local Python logs are not CloudTrail. |

## First deployment gate

Before enabling S3, Textract, Bedrock, or SNS, configure a dedicated least-privilege role/profile locally and verify caller identity. Keep credentials outside source control and outside the Streamlit UI. The app should continue working with local SQLite and rule-based explanations when AWS is not configured.

Required checks before a real-data pilot:

- User consent, purpose limitation, data minimization, retention, and deletion policy.
- Private bucket and KMS configuration, including who can decrypt objects.
- IAM allow-list limited to the exact bucket prefix, KMS key, Textract operation, Bedrock model, and SNS topic required.
- Authentication and tested business-level data isolation in the app.
- Verified backups, migrations, incident handling, and audit retention.
- End-to-end AWS integration tests in a non-production account.

## AWS documentation checked

- [Amazon Forecast document history](https://docs.aws.amazon.com/forecast/latest/dg/doc-history.html)
- [Textract endpoints and quotas](https://docs.aws.amazon.com/general/latest/gr/textract.html)
- [AppFlow endpoints and quotas](https://docs.aws.amazon.com/general/latest/gr/appflow.html)
- [SNS endpoints and quotas](https://docs.aws.amazon.com/general/latest/gr/sns.html)
- [S3 endpoints and quotas](https://docs.aws.amazon.com/general/latest/gr/s3.html)
- [Bedrock model/Region compatibility](https://docs.aws.amazon.com/bedrock/latest/userguide/models-region-compatibility.html)
- [Bedrock endpoint Region availability](https://docs.aws.amazon.com/bedrock/latest/userguide/endpoints-region-availability.html)
- [Bedrock cross-Region inference](https://docs.aws.amazon.com/bedrock/latest/userguide/geographic-cross-region-inference.html)
