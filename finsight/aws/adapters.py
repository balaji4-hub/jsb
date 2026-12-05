import logging,os,uuid
log=logging.getLogger(__name__)

def aws_client(service_name,region_name=None):
 if os.getenv("FINSIGHT_ENABLE_AWS","false").lower()!="true":
  raise RuntimeError("AWS integration is disabled. Use the local-only launch or explicitly enable AWS.")
 role_arn=os.getenv("FINSIGHT_AWS_ROLE_ARN")
 if not role_arn:raise RuntimeError("FinSight role is required; direct IAM user credentials are refused.")
 import boto3
 region=region_name or os.getenv("FINSIGHT_AWS_REGION","ap-south-1")
 profile=os.getenv("FINSIGHT_AWS_PROFILE")
 source=boto3.Session(profile_name=profile,region_name=region)
 caller=source.client("sts",region_name=region).get_caller_identity()
 if caller["Arn"].endswith(":root"):raise RuntimeError("Root credentials are refused for FinSight AWS operations.")
 target_account=role_arn.split(":")[4] if role_arn.startswith("arn:") else ""
 if target_account!=caller["Account"]:raise RuntimeError("FinSight role and source profile must belong to the same AWS account.")
 response=source.client("sts",region_name=region).assume_role(RoleArn=role_arn,RoleSessionName="FinSightLocal-"+uuid.uuid4().hex[:12],DurationSeconds=900)
 credentials=response["Credentials"]
 role_session=boto3.Session(aws_access_key_id=credentials["AccessKeyId"],aws_secret_access_key=credentials["SecretAccessKey"],aws_session_token=credentials["SessionToken"],region_name=region)
 return role_session.client(service_name,region_name=region)

def s3_upload(data,key):
 bucket=os.getenv("FINSIGHT_S3_BUCKET")
 if not bucket:return {"status":"unconfigured"}
 try:
  kms_key=os.getenv("FINSIGHT_KMS_KEY_ID")
  args={"Bucket":bucket,"Key":key,"Body":data}
  if kms_key:
   args["ServerSideEncryption"]="aws:kms"
   args["SSEKMSKeyId"]=kms_key
  else:
   args["ServerSideEncryption"]="AES256"
  aws_client("s3").put_object(**args)
  return {"status":"uploaded","key":key}
 except Exception as e:log.exception("S3 upload failed");return {"status":"error","detail":type(e).__name__}

def sns_publish(message):
 if os.getenv("FINSIGHT_SNS_ENABLED","false").lower()!="true":return {"status":"disabled"}
 topic=os.getenv("FINSIGHT_SNS_TOPIC_ARN")
 if not topic:return {"status":"unconfigured"}
 try:
  result=aws_client("sns").publish(TopicArn=topic,Subject="FinSight alert",Message=message)
  return {"status":"sent","message_id":result.get("MessageId")}
 except Exception as e:log.exception("SNS failed");return {"status":"error","detail":type(e).__name__}
