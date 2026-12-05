param([switch]$CheckOnly, [switch]$EnableBedrock, [switch]$EnableTextract)
$ErrorActionPreference = "Stop"

$awsExe = (Get-Command aws.exe -ErrorAction SilentlyContinue).Source
if (-not $awsExe) {
    $awsExe = Join-Path $env:LOCALAPPDATA "Programs\Amazon\AWSCLIV2\aws.exe"
}
if (-not (Test-Path -LiteralPath $awsExe)) { throw "AWS CLI was not found. Install AWS CLI v2 first." }

$profileName = "finsight-user"
$expectedAccount = "067442118625"
$region = "ap-south-1"
$roleArn = "arn:aws:iam::067442118625:role/FinSightAppAccess"
$bucketName = "finsight-archive-067442118625"

$identityJson = & $awsExe sts get-caller-identity --profile $profileName --region $region
if ($LASTEXITCODE -ne 0) { throw "Could not authenticate the finsight-user profile." }
$identity = $identityJson | ConvertFrom-Json
if ($identity.Account -ne $expectedAccount) { throw "Wrong AWS account. FinSight expected $expectedAccount but received $($identity.Account)." }
if ($identity.Arn -match ":root$") { throw "Root credentials are not allowed for this launcher." }

$roleIdentity = & $awsExe sts assume-role --role-arn $roleArn --role-session-name FinSightLauncherCheck --duration-seconds 900 --profile $profileName --region $region --query "AssumedRoleUser.Arn" --output text
if ($LASTEXITCODE -ne 0 -or $roleIdentity -notlike "arn:aws:sts::${expectedAccount}:assumed-role/FinSightAppAccess/*") { throw "FinSightAppAccess could not be assumed; the app will not start with AWS enabled." }
if ($CheckOnly) {
    Write-Host "AWS account and FinSightAppAccess checks passed."
    return
}

$env:FINSIGHT_ENABLE_AWS = "true"
$env:FINSIGHT_AWS_PROFILE = $profileName
$env:FINSIGHT_AWS_ROLE_ARN = $roleArn
$env:FINSIGHT_AWS_REGION = $region
$env:FINSIGHT_S3_BUCKET = $bucketName
$env:FINSIGHT_TEXTRACT_ENABLED = if ($EnableTextract) { "true" } else { "false" }
$env:FINSIGHT_BEDROCK_ENABLED = if ($EnableBedrock) { "true" } else { "false" }
$env:FINSIGHT_BEDROCK_MODEL_ID = "amazon.nova-lite-v1:0"
$env:FINSIGHT_SNS_ENABLED = "false"
$env:FINSIGHT_SNS_TOPIC_ARN = ""

Set-Location -LiteralPath $PSScriptRoot
& (Join-Path $PSScriptRoot ".venv\Scripts\streamlit.exe") run app.py
