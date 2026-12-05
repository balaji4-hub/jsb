import json,logging
log=logging.getLogger()
def handler(event,context):
 try:
  p=event.get("detail",event);business_id=p["business_id"]
  if not business_id:raise ValueError("business_id is required")
  return {"statusCode":200,"body":json.dumps({"status":"accepted","business_id":business_id,"note":"Wire the deployment-specific worker and database before production."})}
 except Exception as e:
  log.exception("Invalid analysis event")
  return {"statusCode":400,"body":json.dumps({"error":str(e)})}
