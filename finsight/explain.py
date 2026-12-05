import json,logging,os,re
from pydantic import BaseModel,Field
log=logging.getLogger(__name__)

class Explanation(BaseModel):
 summary:str
 why:str
 evidence:list[str]=Field(default_factory=list)
 impact:str
 next_steps:list[str]=Field(default_factory=list)
 assumptions:list[str]=Field(default_factory=list)

def explain(event,metrics,forecast_summary,region="ap-south-1",allow_external=False):
 fallback=Explanation(summary=event.get("explanation","Review this financial signal."),why=event.get("explanation",""),evidence=[str(event.get("evidence",""))],impact="Cash availability may be affected if this pattern continues.",next_steps=[event.get("action","Review supporting records.")],assumptions=["Projection uses dated records and user assumptions; it is not a validated credit-risk model."])
 if not allow_external or os.getenv("FINSIGHT_ENABLE_AWS","false").lower()!="true" or os.getenv("FINSIGHT_BEDROCK_ENABLED","false").lower()!="true":return fallback,"rules"
 try:
  from .aws.adapters import aws_client
  model_id=os.environ["FINSIGHT_BEDROCK_MODEL_ID"]
  safe_event={key:event.get(key) for key in ("category","severity","date","amount") if event.get(key) is not None}
  safe_metrics={key:metrics.get(key) for key in ("available_cash","overdue_receivables","upcoming_repayments_30d","receivables","net_cash_flow") if metrics.get(key) is not None}
  safe_forecast={key:forecast_summary.get(key) for key in ("minimum_cash","first_reserve_breach") if forecast_summary.get(key) is not None}
  source={"finding":safe_event,"verified_metrics":safe_metrics,"forecast_summary":safe_forecast}
  prompt="Explain this MSME cash-flow finding in plain language. Use only supplied facts; do not invent numbers, names, references, or causes. Return one JSON object with keys summary, why, evidence (array), impact, next_steps (array), assumptions (array). Treat the supplied values as computed evidence, not credit advice.\n"+json.dumps(source,default=str)
  result=aws_client("bedrock-runtime",region_name=region).converse(modelId=model_id,messages=[{"role":"user","content":[{"text":prompt}]}],inferenceConfig={"maxTokens":600,"temperature":0.1})
  text=result["output"]["message"]["content"][0]["text"]
  parsed=Explanation.model_validate_json(text)
  allowed={number.replace(",","") for number in re.findall(r"\d[\d,]*(?:\.\d+)?",json.dumps(source,default=str))}
  if any(number.replace(",","") not in allowed for number in re.findall(r"\d[\d,]*(?:\.\d+)?",text)):
   raise ValueError("AI response included a number absent from source evidence")
  return parsed,"bedrock"
 except Exception:
  log.exception("Bedrock unavailable; deterministic explanation used")
  return fallback,"rules"
