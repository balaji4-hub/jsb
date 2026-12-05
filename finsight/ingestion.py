from __future__ import annotations
import hashlib, io, os, re
import pandas as pd

ALIASES={"date":["date","transaction date","txn_date","value date"],"amount":["amount","transaction amount","debit/credit","value"],"description":["description","narration","particulars","details","merchant"],"direction":["direction","type","transaction type","dr/cr"],"category":["category","expense category","account"],"reference":["reference","reference number","txn id","transaction id","invoice number"]}
MAX_BYTES=max(1,min(100,int(os.getenv('FINSIGHT_MAX_UPLOAD_MB','15'))))*1024*1024

def _norm(s):return re.sub(r"[^a-z0-9]+"," ",str(s).lower()).strip()

def _textract_tables(content):
 if len(content)>5*1024*1024:
  raise ValueError("Synchronous Textract accepts files up to 5 MB in this importer. Use a smaller PDF or a deployed asynchronous S3 workflow.")
 try:
  from .aws.adapters import aws_client
  response=aws_client("textract",region_name=os.getenv("FINSIGHT_AWS_REGION","ap-south-1")).analyze_document(Document={"Bytes":content},FeatureTypes=["TABLES"])
 except Exception as e:
  code=(getattr(e,"response",{}) or {}).get("Error",{}).get("Code","")
  if code in ("SubscriptionRequiredException","OptInRequired"):
   raise ValueError("Amazon Textract is not activated for this AWS account yet. Activate or verify Textract with AWS; local text-table PDF parsing remains available.") from e
  raise ValueError("Amazon Textract could not process this PDF. Check AWS region, assumed-role permission, document format, and service availability.") from e
 blocks=response.get("Blocks",[]);by_id={b.get("Id"):b for b in blocks};tables=[]
 for table in [b for b in blocks if b.get("BlockType")=="TABLE"]:
  grid={}
  for relation in table.get("Relationships",[]):
   if relation.get("Type")!="CHILD":continue
   for cell_id in relation.get("Ids",[]):
    cell=by_id.get(cell_id,{})
    if cell.get("BlockType")!="CELL":continue
    words=[]
    for childrel in cell.get("Relationships",[]):
     if childrel.get("Type")=="CHILD":
      for word_id in childrel.get("Ids",[]):
       word=by_id.get(word_id,{})
       if word.get("BlockType")=="WORD":words.append(word.get("Text",""))
       elif word.get("BlockType")=="SELECTION_ELEMENT" and word.get("SelectionStatus")=="SELECTED":words.append("X")
    grid.setdefault(cell.get("RowIndex",0),{})[cell.get("ColumnIndex",0)]=" ".join(words).strip()
  if not grid:continue
  width=max(max(row) for row in grid.values())
  rows=[[grid.get(ri,{}).get(ci,"") for ci in range(1,width+1)] for ri in sorted(grid)]
  if rows:tables.append(pd.DataFrame(rows[1:],columns=rows[0]))
 if not tables:raise ValueError("Textract found no usable tables in the PDF.")
 return pd.concat(tables,ignore_index=True)

def _pdf_text_table(content):
 from pypdf import PdfReader
 reader=PdfReader(io.BytesIO(content))
 if reader.is_encrypted:raise ValueError("Encrypted PDFs are not supported; provide an unlocked copy.")
 text="\n".join(page.extract_text() or "" for page in reader.pages)
 lines=text.splitlines()
 for i,line in enumerate(lines):
  normalized=_norm(line)
  if "date" not in normalized or not any(token in normalized for token in ("amount","debit credit","transaction amount")):continue
  block="\n".join(lines[i:])
  candidates=[]
  if "," in line:candidates.append(lambda:pd.read_csv(io.StringIO(block)))
  if "\t" in line:candidates.append(lambda:pd.read_csv(io.StringIO(block),sep="\t"))
  candidates.append(lambda:pd.read_fwf(io.StringIO(block)))
  for load in candidates:
   try:
    frame=load()
    normalized_columns={_norm(c) for c in frame.columns}
    if any(_norm(a) in normalized_columns for a in ALIASES["date"]) and any(_norm(a) in normalized_columns for a in ALIASES["amount"]):
     return frame
   except Exception:continue
 raise ValueError("This PDF does not contain a clear bank-transaction table. If it is a customer invoice or supplier bill, choose that record type above; otherwise convert the statement table to CSV/Excel or use enabled Textract.")

def parse_upload(filename,content,allow_remote_processing=False):
 if len(content)>MAX_BYTES:raise ValueError("File exceeds 15 MB limit.")
 ext=filename.lower().rsplit(".",1)[-1] if "." in filename else ""
 if ext not in {"csv","xlsx","xls","pdf"}:raise ValueError("Supported formats: CSV, XLSX, XLS, PDF.")
 if ext=="pdf":
  if allow_remote_processing and os.getenv("FINSIGHT_ENABLE_AWS","false").lower()=="true" and os.getenv("FINSIGHT_TEXTRACT_ENABLED","").lower()=="true":frame=_textract_tables(content)
  else:frame=_pdf_text_table(content)
 else:
  try:frame=pd.read_csv(io.BytesIO(content)) if ext=="csv" else pd.read_excel(io.BytesIO(content))
  except Exception as e:raise ValueError(f"Could not parse {ext.upper()} file: {e}") from e
 frame.columns=[str(c).strip() for c in frame.columns];cols={_norm(c):c for c in frame.columns};mapping={}
 for key,aliases in ALIASES.items():
  for alias in aliases:
   if _norm(alias) in cols:mapping[key]=cols[_norm(alias)];break
 debit_col=next((cols[_norm(x)] for x in ("debit","debit amount","withdrawal","withdrawal amount") if _norm(x) in cols),None)
 credit_col=next((cols[_norm(x)] for x in ("credit","credit amount","deposit","deposit amount") if _norm(x) in cols),None)
 separate_amounts="amount" not in mapping and (debit_col is not None or credit_col is not None)
 if separate_amounts:
  if "date" not in mapping:raise ValueError("A date column is required. Found: "+", ".join(frame.columns))
  def money(series):
   raw=series.astype("string").str.strip()
   negative=raw.str.match(r"^\(.*\)$",na=False)
   cleaned=raw.str.replace("[\u20b9$,\\s]","",regex=True).str.replace(r"(CR|DR)$","",case=False,regex=True)
   values=pd.to_numeric(cleaned,errors="coerce")
   return values.where(~negative,-values.abs())
  debit=money(frame[debit_col]) if debit_col else pd.Series(0.0,index=frame.index)
  credit=money(frame[credit_col]) if credit_col else pd.Series(0.0,index=frame.index)
  signed=credit.fillna(0)-debit.fillna(0)
  signed=signed.where(debit.notna()|credit.notna(),float("nan"))
  frame["__finsight_signed_amount__"]=signed
  mapping["amount"]="__finsight_signed_amount__"
 if "date" not in mapping or "amount" not in mapping:raise ValueError("A date and amount column are required; separate Debit and Credit columns are also supported. Found: "+", ".join(frame.columns))
 out=pd.DataFrame({k:frame[mapping[k]] if k in mapping else "" for k in ALIASES})
 if separate_amounts:out["direction"]=""
 def parse_date(value):
  if pd.isna(value):return pd.NaT
  raw=str(value).strip()
  if re.fullmatch(r"\d{4}-\d{2}-\d{2}",raw):return pd.to_datetime(raw,format="%Y-%m-%d",errors="coerce").date()
  parsed=pd.to_datetime(raw,errors="coerce",dayfirst=True)
  return pd.NaT if pd.isna(parsed) else parsed.date()
 out["source_row"]=range(2,len(out)+2);out["txn_date"]=out.date.map(parse_date)
 def money(series):
  raw=series.astype("string").str.strip()
  negative=raw.str.match(r"^\(.*\)$",na=False)
  cleaned=raw.str.replace("[\u20b9$,\\s]","",regex=True).str.replace(r"(CR|DR)$","",case=False,regex=True)
  values=pd.to_numeric(cleaned,errors="coerce")
  return values.where(~negative,-values.abs())
 out["amount_num"]=money(out.amount)
 def signed(row):
  value=row.amount_num;direction=str(row.direction).lower()
  if pd.isna(value):return None
  if value>=0 and any(x in direction for x in ("debit","dr","expense","outflow")):return -float(value)
  if value<0 and any(x in direction for x in ("credit","cr","income","inflow")):return abs(float(value))
  return float(value)
 out["signed_amount"]=out.apply(signed,axis=1);out["rejection_reason"]=""
 out.loc[out.txn_date.isna(),"rejection_reason"]+="Invalid or missing date; "
 out.loc[out.signed_amount.isna(),"rejection_reason"]+="Invalid or missing amount; "
 out.loc[out.signed_amount==0,"rejection_reason"]+="Zero amount; "
 for col,default in [("description",""),("category","other"),("reference","")]:
  out[col]=out[col].fillna(default).astype(str).str.strip()
 out["category"]=out.category.replace("","other")
 out["direction"]=out.signed_amount.map(lambda value:"inflow" if pd.notna(value) and value>0 else "outflow")
 return out


def _parse_doc_date(value):
 if value is None:return None
 raw=str(value).strip()
 parsed=pd.to_datetime(raw,format="%Y-%m-%d",errors="coerce") if re.fullmatch(r"\d{4}-\d{2}-\d{2}",raw) else pd.to_datetime(raw,errors="coerce",dayfirst=True)
 return None if pd.isna(parsed) else parsed.date()

def _parse_doc_amount(value):
 if value is None:return None
 text=str(value).strip()
 negative=text.startswith("(") and text.endswith(")")
 cleaned=re.sub(r"[^0-9.\-]","",text)
 try:amount=float(cleaned)
 except (TypeError,ValueError):return None
 return -abs(amount) if negative else amount

def _extract_document_fields(text):
 """Extract labeled invoice/bill fields from local PDF text; never infer totals."""
 lines=[line.strip() for line in text.splitlines() if line.strip()]
 joined="\n".join(lines)
 def labelled(pattern):
  match=re.search(pattern,joined,re.IGNORECASE|re.MULTILINE)
  return match.group(1).strip() if match else None
 reference=labelled(r"(?:invoice|bill)\s*(?:number|no\.?|#|ref(?:erence)?)\s*[:#\-]?\s*([A-Z0-9][A-Z0-9/_.\-]{1,})")
 supplier=labelled(r"(?:supplier|vendor|seller|merchant)\s*[:\-]\s*([^\n]{2,120})")
 date_pattern=r"(\d{1,2}[/-]\d{1,2}[/-]\d{2,4}|\d{4}-\d{2}-\d{2})"
 bill_date=labelled(r"(?:invoice\s+date|bill\s+date|date\s+of\s+issue|issue\s+date|dated)\s*[:\-]?\s*"+date_pattern)
 due_date=labelled(r"(?:due\s+date|payment\s+due|pay\s+by)\s*[:\-]?\s*"+date_pattern)
 amount_labels=("amount due","balance due","grand total","total payable","net payable","invoice total","bill total","total amount")
 amounts=[]
 for label in amount_labels:
  for match in re.finditer(r"(?im)^.*?"+re.escape(label)+r"\s*[:\-]?\s*(?:(?:INR|Rs\.?|"+chr(0x20b9)+r")\s*)?([0-9][0-9,]*(?:\.[0-9]{1,2})?)",joined):
   value=_parse_doc_amount(match.group(1))
   if value is not None and value>0:amounts.append((label,value))
 if amounts:
  # Prefer a single strongest label; if multiple strongest values conflict, request review.
  strongest=[item for item in amounts if item[0] in ("amount due","balance due","grand total","total payable","net payable")]
  choices=strongest or amounts
  distinct={round(item[1],2) for item in choices}
  amount=next(iter(distinct)) if len(distinct)==1 else None
 else:amount=None
 if supplier is None and lines:
  candidates=[x for x in lines[:6] if not re.search(r"(?i)(invoice|tax|gst|bill|date|phone|email|www\\.)",x) and len(x)<120]
  supplier=candidates[0] if candidates else None
 return {"supplier":supplier,"reference":reference,"bill_date":_parse_doc_date(bill_date),
         "due_date":_parse_doc_date(due_date),"amount":amount,
         "amount_ambiguous":bool(amounts and amount is None),"text_found":bool(lines)}

def parse_document_fields(filename,content):
 """Read likely invoice/bill fields from CSV, Excel, or a text-based PDF."""
 if len(content)>MAX_BYTES:raise ValueError("File exceeds the configured upload size limit.")
 ext=filename.lower().rsplit(".",1)[-1] if "." in filename else ""
 if ext not in {"csv","xlsx","xls","pdf"}:raise ValueError("Supported formats: CSV, XLSX, XLS, PDF.")
 if ext=="pdf":
  try:
   from pypdf import PdfReader
   reader=PdfReader(io.BytesIO(content))
   if reader.is_encrypted:raise ValueError("Encrypted PDFs are not supported; provide an unlocked copy.")
   text="\n".join(page.extract_text() or "" for page in reader.pages)
  except ValueError:raise
  except Exception as exc:raise ValueError("Could not read this PDF. Try an unlocked text PDF or enter the bill details manually.") from exc
  if not text.strip():raise ValueError("No readable text was found. This may be a scanned image; enter the bill details manually or use an enabled OCR service.")
  return _extract_document_fields(text)
 try:frame=pd.read_csv(io.BytesIO(content)) if ext=="csv" else pd.read_excel(io.BytesIO(content))
 except Exception as exc:raise ValueError(f"Could not parse {ext.upper()} file: {exc}") from exc
 if frame.empty:raise ValueError("This file has no data rows.")
 cols={_norm(c):c for c in frame.columns}
 def col(*names):
  return next((cols[_norm(name)] for name in names if _norm(name) in cols),None)
 amount_col=col("amount due","balance due","grand total","total payable","net payable","invoice total","bill total","amount","total")
 if not amount_col:raise ValueError("Could not find an amount column. Add an Amount or Total column, or enter bill details manually.")
 row=frame.iloc[0]
 amount=_parse_doc_amount(row[amount_col])
 date_col=col("due date","payment due","pay by")
 bill_date_col=col("invoice date","bill date","date")
 vendor_col=col("supplier","vendor","seller","merchant","customer")
 ref_col=col("invoice number","bill number","reference","invoice no","bill no")
 return {"supplier":str(row[vendor_col]).strip() if vendor_col and pd.notna(row[vendor_col]) else None,
         "reference":str(row[ref_col]).strip() if ref_col and pd.notna(row[ref_col]) else None,
         "bill_date":_parse_doc_date(row[bill_date_col]) if bill_date_col else None,
         "due_date":_parse_doc_date(row[date_col]) if date_col else None,
         "amount":amount,"amount_ambiguous":False,"text_found":True}

def txn_fingerprint(d,amount,description,reference=""):
 raw="|".join([str(d),f"{float(amount):.2f}",_norm(description),str(reference).strip().lower()])
 return hashlib.sha256(raw.encode()).hexdigest()

def batch_fingerprint(filename,content):return hashlib.sha256(filename.lower().encode()+content).hexdigest()
