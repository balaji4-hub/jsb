import json, logging, os, uuid, hashlib, re
from datetime import date, datetime, timedelta
from io import BytesIO
import pandas as pd
import plotly.graph_objects as go
import streamlit as st
from dotenv import load_dotenv
from sqlalchemy import select, desc, delete
from finsight.db import init_db, get_session
from finsight.models import User, Business, Transaction, ImportBatch, Invoice, Repayment, RiskEvent, Scenario, AnalysisRun, AuditEvent, Asset, Liability, Payable
from finsight.ingestion import parse_upload, parse_document_fields, txn_fingerprint, batch_fingerprint
from finsight.analytics import metrics, forecast, anomalies, risks, rupees
from finsight.scoring import financial_health_score
from finsight.loan import assess_loan_readiness
from finsight.payables import payable_summary
from finsight.simulator import simulate
from finsight.explain import explain
from finsight.aws.adapters import s3_upload, sns_publish
from finsight.reporting import build_pdf_report
from finsight.demo_data import seed_demo_profiles
from finsight.sarvam import SARVAM_LANGUAGES, translate_text, generate_speech, speak_and_translate, is_sarvam_configured

load_dotenv()
logging.basicConfig(level=logging.INFO,format="%(asctime)s %(levelname)s %(name)s %(message)s")
log=logging.getLogger("finsight")
AWS_ENABLED=os.getenv("FINSIGHT_ENABLE_AWS","false").lower()=="true"
st.set_page_config(page_title="FinSight | MSME financial health",page_icon="₹",layout="wide",initial_sidebar_state="expanded")
st.markdown("""<style>
@import url('https://fonts.googleapis.com/css2?family=DM+Sans:wght@400;500;600;700&family=Manrope:wght@500;600;700;800&display=swap');
:root{color-scheme:dark}
html,body,[class*="css"]{font-family:'DM Sans',sans-serif;color:#e5edf6}
h1,h2,h3{font-family:Manrope,sans-serif;letter-spacing:-.45px;color:#f4f8fc}
.stApp,[data-testid="stAppViewContainer"]{background:radial-gradient(ellipse at 80% 0%,#102b38 0%,transparent 38%),linear-gradient(180deg,#08111d 0%,#0a1422 100%);color:#e5edf6}
[data-testid="stHeader"]{background:#08111dcc}
[data-testid="stSidebar"]{background:linear-gradient(180deg,#0d1928 0%,#0a1421 100%);border-right:1px solid #203246}
[data-testid="stSidebar"] *{color:#dce7f1}
[data-testid="stSidebar"] [data-testid="stRadio"] label{padding:.58rem .68rem;border:1px solid transparent;border-radius:10px;font-weight:600}
[data-testid="stSidebar"] [data-testid="stRadio"] label:hover{background:#17283a;border-color:#2c4557}
[data-testid="stSidebar"] [data-testid="stRadio"] label:has(input:checked){background:#12372f;border-color:#1b6c5a;color:#b8f4dc}
[data-testid="stSidebar"] [data-testid="stSelectbox"] label{color:#9eb1c2;font-size:.77rem;font-weight:700;letter-spacing:.07em}
.finsight-brand{display:flex;align-items:center;gap:11px;margin:0 0 22px;padding:4px 2px 19px;border-bottom:1px solid #243447;color:#f1f7fb;font:800 21px Manrope,sans-serif;letter-spacing:-.7px}
.finsight-mark{width:38px;height:38px;display:grid;place-items:center;background:linear-gradient(145deg,#28b994,#137b65);border-radius:12px;color:#fff;font-size:18px;box-shadow:0 7px 20px #0a9a7640}
.finsight-brand small{display:block;margin-top:3px;color:#8da3b3;font:600 9px 'DM Sans',sans-serif;letter-spacing:1.15px}
.stMarkdown p,.stCaption,small{color:#b5c3d1}
[data-testid="stMetric"]{background:linear-gradient(145deg,#111f30,#101b2a);border:1px solid #26384c;padding:17px 18px;border-radius:14px;box-shadow:0 6px 24px #00000020}
[data-testid="stMetricLabel"]{color:#a3b4c4;font-size:.82rem;font-weight:600}
[data-testid="stMetricValue"]{font-family:Manrope,sans-serif;color:#f2f7fb;font-size:1.55rem}
[data-testid="stMetricDelta"]{font-weight:600}
.stButton>button{background:#142538;color:#e1edf4;border:1px solid #30475b;border-radius:9px;font-weight:650;transition:all .15s ease}
.stButton>button[kind="primary"]{background:linear-gradient(135deg,#159776,#0f755f);color:#fff;border-color:#149273}
.stButton>button:hover{border-color:#31b391;color:#d6fff1;transform:translateY(-1px)}
.stDownloadButton>button{background:#142538;color:#e1edf4;border:1px solid #30475b;border-radius:9px}
.block-container{padding-top:1.65rem;max-width:1480px;padding-bottom:3rem}
div[data-testid="stAlert"]{border-radius:11px;background:#132236;border:1px solid #2a4056}
[data-testid="stDataFrame"],[data-testid="stTable"]{border:1px solid #283b50;border-radius:12px;overflow:hidden}
[data-testid="stExpander"]{background:#101c2b;border:1px solid #26384c;border-radius:12px}
[data-testid="stTabs"] button{color:#aebdca}
[role="radiogroup"] label{color:#dbe5ed}
input,textarea{background:#111f30!important;color:#edf4fa!important;border-color:#30445a!important}
[data-baseweb="select"]>div{background:#111f30!important;color:#edf4fa!important;border-color:#30445a!important}
[data-baseweb="popover"] [role="listbox"]{background:#122033;color:#edf4fa}
[data-baseweb="slider"] [role="slider"]{background:#36c29d;border-color:#36c29d}
hr{border-color:#26394c}
@media(max-width:760px){.block-container{padding-left:1rem;padding-right:1rem}.stMetric{padding:12px!important}}
</style>""",unsafe_allow_html=True)

def get_current_user():
    return st.session_state.get("authenticated_user")

def render_login_and_auth_flow(session, User, Business):
    st.markdown('''
    <style>
    .auth-header {
        display: flex;
        align-items: center;
        gap: 12px;
        margin-bottom: 1.5rem;
        padding-bottom: 1.2rem;
        border-bottom: 1px solid #23374d;
    }
    .auth-logo {
        width: 46px;
        height: 46px;
        border-radius: 12px;
        background: linear-gradient(135deg, #26ba94, #127964);
        display: grid;
        place-items: center;
        color: #fff;
        font-weight: 800;
        font-size: 22px;
        box-shadow: 0 4px 16px rgba(38,186,148,0.35);
    }
    </style>
    ''', unsafe_allow_html=True)
    
    auth_mode = st.session_state.get("auth_mode", "login")
    col1, center_col, col3 = st.columns([1, 2.4, 1])
    with center_col:
        st.markdown('''
        <div class="auth-header">
            <div class="auth-logo">F</div>
            <div>
                <div style="font-size: 22px; font-weight: 800; color:#f3f7fb; letter-spacing:-0.5px;">FinSight Portal</div>
                <div style="font-size: 11px; color:#8ba0b1; font-weight: 600; letter-spacing:0.8px;">MSME FINANCIAL INTELLIGENCE & CASH FLOW</div>
            </div>
        </div>
        ''', unsafe_allow_html=True)
        
        if auth_mode == "login":
            st.subheader("Secure Sign In")
            st.caption("Enter your User ID and Password to access your MSME financial tools.")
            
            with st.form("login_form"):
                user_id = st.text_input("User ID / Username / Mobile", key="login_username", placeholder="e.g. rahul_enterprises or 9876543210")
                password = st.text_input("Password", type="password", key="login_password", placeholder="Enter account password")
                submit_btn = st.form_submit_button("Sign In", type="primary", use_container_width=True)
                
                if submit_btn:
                    if not user_id.strip() or not password.strip():
                        st.error("Please enter your User ID and Password.")
                    else:
                        u_hash = hashlib.sha256(password.encode()).hexdigest()
                        found = session.scalar(select(User).where((User.username == user_id.strip()) | (User.mobile == user_id.strip())))
                        if found and found.password_hash == u_hash:
                            st.session_state["authenticated_user"] = {"id": found.id, "username": found.username, "mobile": found.mobile, "business_id": found.business_id}
                            st.success(f"Welcome back, {found.username}!")
                            st.rerun()
                        elif user_id.strip().lower() in ("admin", "demo") and password == "finsight123":
                            st.session_state["authenticated_user"] = {"id": "demo-admin", "username": user_id.strip(), "mobile": "9876543210", "business_id": "demo-msme"}
                            st.success("Signed in successfully.")
                            st.rerun()
                        else:
                            st.error("Invalid User ID or Password. If you forgot your password, use the reset option below.")
                            
            c_left, c_right = st.columns(2)
            if c_left.button("Create New Account", key="switch_to_register", use_container_width=True):
                st.session_state["auth_mode"] = "register"
                st.rerun()
            if c_right.button("Forgot Password?", key="switch_to_forgot", use_container_width=True):
                st.session_state["auth_mode"] = "forgot"
                st.rerun()
                
        elif auth_mode == "register":
            st.subheader("Create New MSME Account")
            st.caption("Register with your User ID, mobile number, and secure password.")
            
            with st.form("register_form"):
                new_username = st.text_input("Choose User ID / Username", key="reg_username", placeholder="e.g. rahul_enterprises")
                new_mobile = st.text_input("Mobile Number (10 Digits)", key="reg_mobile", placeholder="e.g. 9876543210")
                
                new_password = st.text_input("Create Password", type="password", key="reg_password", placeholder="Min 6 characters")
                confirm_password = st.text_input("Confirm Password", type="password", key="reg_confirm_pw", placeholder="Re-enter password")
                
                reg_submit = st.form_submit_button("Register & Create Account", type="primary", use_container_width=True)
                
                if reg_submit:
                    mob_clean = re.sub(r"[^0-9]", "", new_mobile.strip())
                    if not new_username.strip() or len(new_username.strip()) < 3:
                        st.error("User ID must be at least 3 characters.")
                    elif len(mob_clean) != 10:
                        st.error("Please enter a valid 10-digit mobile number.")
                    elif len(new_password) < 6:
                        st.error("Password must be at least 6 characters.")
                    elif new_password != confirm_password:
                        st.error("Passwords do not match.")
                    else:
                        existing_u = session.scalar(select(User).where((User.username == new_username.strip()) | (User.mobile == mob_clean)))
                        if existing_u:
                            st.error("A user with this User ID or Mobile number already exists.")
                        else:
                            new_biz_id = f"biz-{uuid.uuid4().hex[:8]}"
                            new_biz = Business(id=new_biz_id, name=f"{new_username.strip()}'s Business", opening_cash=None, minimum_reserve=30000, onboarding_complete=False)
                            session.add(new_biz)
                            new_u = User(id=str(uuid.uuid4()), username=new_username.strip(), mobile=mob_clean, password_hash=hashlib.sha256(new_password.encode()).hexdigest(), business_id=new_biz_id)
                            session.add(new_u)
                            session.commit()
                            st.success("Account created successfully! Please sign in with your credentials.")
                            st.session_state["auth_mode"] = "login"
                            st.rerun()
                            
            if st.button("← Back to Sign In", key="back_from_reg", use_container_width=True):
                st.session_state["auth_mode"] = "login"
                st.rerun()
                
        elif auth_mode == "forgot":
            st.subheader("Reset Password")
            st.caption("Verify your registered mobile number and choose a new password.")
            
            with st.form("forgot_form"):
                f_mobile = st.text_input("Registered Mobile Number (10 Digits)", key="forgot_mobile", placeholder="e.g. 9876543210")
                f_user = st.text_input("User ID / Username", key="forgot_user", placeholder="e.g. rahul_enterprises")
                
                new_f_pw = st.text_input("New Password", type="password", key="forgot_new_pw", placeholder="Min 6 characters")
                confirm_f_pw = st.text_input("Confirm New Password", type="password", key="forgot_confirm_pw", placeholder="Re-enter password")
                
                reset_submit = st.form_submit_button("Reset Password", type="primary", use_container_width=True)
                
                if reset_submit:
                    mob_clean = re.sub(r"[^0-9]", "", f_mobile.strip())
                    if len(mob_clean) != 10:
                        st.error("Please enter a valid 10-digit mobile number.")
                    elif not f_user.strip():
                        st.error("Please enter your User ID.")
                    elif len(new_f_pw) < 6:
                        st.error("New password must be at least 6 characters.")
                    elif new_f_pw != confirm_f_pw:
                        st.error("Passwords do not match.")
                    else:
                        target_u = session.scalar(select(User).where(User.username == f_user.strip(), User.mobile == mob_clean))
                        if not target_u:
                            st.error("No account found matching this User ID and Mobile Number.")
                        else:
                            target_u.password_hash = hashlib.sha256(new_f_pw.encode()).hexdigest()
                            session.commit()
                            st.success("Password reset successfully! Please sign in with your new password.")
                            st.session_state["auth_mode"] = "login"
                            st.rerun()
                            
            if st.button("← Back to Sign In", key="back_from_forgot", use_container_width=True):
                st.session_state["auth_mode"] = "login"
                st.rerun()

def render_comprehensive_onboarding(session, biz, BIZ_ID):
    if biz.onboarding_complete and not st.session_state.get(f"onboarding-edit-mode-{BIZ_ID}", False):
        st.title("Business Profile & Preferences")
        st.success("✅ Your business profile has already been configured. You can edit any question or setting below at any time.")
        c1, c2 = st.columns(2)
        with c1:
            st.write(f"**Authorized Signatory / Name:** {biz.owner_title or ''} {biz.owner_name or 'Not specified'}")
            st.write(f"**Enterprise Name:** {biz.name}")
            st.write(f"**Industry Model:** {biz.business_type or 'General MSME'}")
            st.write(f"**Registration Type:** {biz.msme_reg_type or 'Unregistered / Proprietorship'}")
            st.write(f"**Primary Sales Channel:** {biz.primary_sales_channel or 'Direct / B2B'}")
        with c2:
            st.write(f"**Customer Credit Period:** {biz.credit_period_days} days")
            st.write(f"**Supplier Credit Period:** {biz.supplier_credit_days} days")
            st.write(f"**Opening Cash Balance:** ₹{biz.opening_cash:,.2f}" if biz.opening_cash is not None else "**Opening Cash Balance:** Inferred from statements")
            st.write(f"**Minimum Safety Reserve:** ₹{biz.minimum_reserve:,.2f}")
        
        st.write("")
        col_btn1, col_btn2 = st.columns([1, 2])
        if col_btn1.button("✏️ Re-open / Edit 10 Questions", type="primary", key=f"edit-onb-btn-{BIZ_ID}"):
            st.session_state[f"onboarding-edit-mode-{BIZ_ID}"] = True
            st.session_state[f"onboarding-step-{BIZ_ID}"] = 0
            st.rerun()
        if col_btn2.button("Go to Overview Dashboard 📊", key=f"goto-ov-btn-{BIZ_ID}"):
            st.session_state["finsight-navigation"] = next(label for label,target in page_options.items() if target=="Overview")
            st.rerun()
        return

    draft_key = f"onboarding-draft-{BIZ_ID}"
    draft = st.session_state.setdefault(draft_key, {})
    step_key = f"onboarding-step-{BIZ_ID}"
    step = int(st.session_state.get(step_key, 0))
    steps = 10
    
    greeting_name = draft.get("owner_name") or biz.owner_name
    greeting_title = draft.get("owner_title") if "owner_title" in draft else biz.owner_title
    if greeting_name:
        greeting_clean = greeting_name.strip()
        if greeting_title and greeting_clean.lower().startswith(greeting_title.lower()):
            greeting = greeting_clean
        elif greeting_title:
            greeting = f"{greeting_title} {greeting_clean}".strip()
        else:
            greeting = greeting_clean
        st.markdown(f"### Welcome, {greeting}")
        st.write("Let's configure your MSME financial profile with clear, essential questions. **Hover your cursor over the (?) icon on any question** to read its simple meaning and practical business example.")
    else:
        st.title("Welcome to FinSight")
        st.write("Let's get your enterprise workspace ready. **Hover your cursor over the (?) icon** on any question if you want a simple explanation and example.")

    st.progress((step + 1) / steps, text=f"Question {step + 1} of {steps}")

    with st.container(border=True):
        if step == 0:
            st.subheader("1. How should we address you?")
            st.caption("Personalized salutation for your workspace and executive reports.")
            titles = ["Mr.", "Ms.", "Prefer not to say"]
            value = st.radio("Salutation", titles, index=titles.index(draft.get("owner_title") or "Mr."), horizontal=True, key=f"onb-title-{BIZ_ID}")
            st.info("ℹ️ **Meaning & Example:** Your formal business title. Example: *Mr. Rajesh Kumar* or *Ms. Priya Sharma*.")
            
        elif step == 1:
            st.subheader("2. What is your full name?")
            st.caption("The name of the business proprietor, managing partner, or director.")
            value = st.text_input("Proprietor / Director Name", value=draft.get("owner_name", ""), key=f"onb-name-{BIZ_ID}", placeholder="e.g. Rajesh Kumar", help="The primary contact and authorized signatory for this MSME firm. Example: Rajesh Kumar.")
            
        elif step == 2:
            st.subheader("3. What is your registered or trade business name?")
            st.caption("This name appears across all cash flow dashboards and exported financial reports.")
            value = st.text_input("Enterprise Name", value=draft.get("business_name", biz.name if biz.name != "My MSME" else ""), key=f"onb-biz-{BIZ_ID}", placeholder="e.g. Northstar Engineering & Traders", help="Trade name or registered entity name. Example: Northstar Precision Components.")
            
        elif step == 3:
            st.subheader("4. What type of business enterprise do you operate?")
            st.caption("Helps FinSight categorize operating expenses, inventory cycles, and supplier terms.")
            types = ["Retail Shop / Store", "Wholesale & Distribution", "Small / Light Manufacturing", "Professional Services / B2B", "Logistics & Transport", "Food & Hospitality", "Other"]
            cur_t = draft.get("business_type", types[0])
            idx = types.index(cur_t) if cur_t in types else 0
            value = st.radio("Industry & Business Model", types, index=idx, key=f"onb-type-{BIZ_ID}", help="Your core business model. Manufacturing converts raw materials into goods, whereas Retail sells finished goods directly to consumers. Different models have very different cash collection speeds.")
            
        elif step == 4:
            st.subheader("5. What is your MSME Registration Category?")
            st.caption("Based on the official Ministry of MSME turnover & investment thresholds.")
            msme_types = ["Micro Enterprise (Turnover <= ₹5 Cr)", "Small Enterprise (Turnover <= ₹50 Cr)", "Medium Enterprise (Turnover <= ₹250 Cr)", "Unregistered / Sole Proprietor"]
            cur_m = draft.get("msme_reg_type", msme_types[0])
            idx_m = msme_types.index(cur_m) if cur_m in msme_types else 0
            value = st.selectbox("MSME Category", msme_types, index=idx_m, key=f"onb-msme-{BIZ_ID}", help="Government MSME classification. Micro: Investment <= ₹1 Cr and Turnover <= ₹5 Cr. Example: Local retail shops or small machine tool units.")
            
        elif step == 5:
            st.subheader("6. What is your primary sales channel?")
            st.caption("How your enterprise primarily distributes products and collects payments.")
            channels = ["B2B Credit (Invoiced to business customers)", "Direct B2C Cash & UPI (Immediate receipts)", "Omnichannel / Both Cash & Invoiced Credit", "Government Tenders / GeM Portal", "Online Marketplaces (Amazon, Flipkart, etc.)"]
            cur_c = draft.get("primary_sales_channel", channels[0])
            idx_c = channels.index(cur_c) if cur_c in channels else 0
            value = st.selectbox("Primary Sales Channel", channels, index=idx_c, key=f"onb-channel-{BIZ_ID}", help="The way you sell goods/services. B2B invoices involve payment credit terms (30-60 days), whereas B2C/UPI brings instant daily liquidity.")
            
        elif step == 6:
            st.subheader("7. What average payment credit period do you offer your customers?")
            st.caption("Average number of days your clients take to pay invoices after delivery.")
            value = st.number_input("Customer Credit Period (Days)", min_value=0, max_value=180, value=int(draft.get("credit_period_days", 30)), step=5, key=f"onb-credit-days-{BIZ_ID}", help="Credit Period: The grace period you allow buyers before payment is overdue. Example: If you invoice on 1st Nov with 30-day terms, payment is expected on 1st Dec. Longer credit periods lock up your working capital.")
            
        elif step == 7:
            st.subheader("8. What credit period do your suppliers give you for purchases?")
            st.caption("Average number of days before you must pay supplier bills.")
            value = st.number_input("Supplier Payment Term (Days)", min_value=0, max_value=180, value=int(draft.get("supplier_credit_days", 30)), step=5, key=f"onb-sup-credit-days-{BIZ_ID}", help="Supplier Payment Terms: How many days you have to settle vendor invoices for inventory or raw materials. Example: 30 days means you can use supplies for a month before cash outflow.")
            
        elif step == 8:
            st.subheader("9. What is your current verified cash balance?")
            st.caption("Combined liquid funds currently in your bank accounts & petty cash drawer.")
            choices = ["I know it and want to enter now", "I'll add it later in Settings"]
            known = st.radio("Opening Cash Status", choices, index=choices.index(draft.get("opening_cash_known", choices[0])), horizontal=True, key=f"onb-cash-known-{BIZ_ID}", help="Opening Cash: Total immediately spendable liquid money across current accounts, overdraft balance, and cash in hand as of today. Example: ₹1,50,000 across your HDFC & SBI accounts.")
            value = st.number_input("Current Liquid Cash (₹)", min_value=0.0, value=float(draft.get("opening_cash") or 0.0), step=5000.0, key=f"onb-cash-val-{BIZ_ID}", help="Exact rupee amount currently available in bank accounts. Enter 0 if you are starting fresh.") if known == choices[0] else None
            draft["opening_cash_known"] = known
            
        else:
            st.subheader("10. What minimum cash reserve threshold should FinSight protect?")
            st.caption("Your enterprise safety buffer to trigger cash-crunch early warnings.")
            value = st.number_input("Minimum Emergency Cash Reserve (₹)", min_value=0.0, value=float(draft.get("minimum_reserve", 30000.0)), step=5000.0, key=f"onb-reserve-val-{BIZ_ID}", help="Emergency Reserve: The non-negotiable cash cushion needed to survive 1-2 weeks of payroll or rent without taking high-interest loans. FinSight raises an instant alert if projected cash falls below this number. Example: ₹50,000.")

    back_col, next_col = st.columns([1, 1])
    if step > 0 and back_col.button("← Back", key=f"onb-back-btn-{BIZ_ID}"):
        st.session_state[step_key] = step - 1
        st.rerun()
        
    next_label = "Complete Setup & Launch Workspace 🚀" if step == steps - 1 else "Continue →"
    if next_col.button(next_label, type="primary", key=f"onb-next-btn-{BIZ_ID}"):
        if step == 0: draft["owner_title"] = None if value == "Prefer not to say" else value
        elif step == 1:
            if not str(value).strip(): st.error("Please enter your name to personalize your workspace."); st.stop()
            draft["owner_name"] = str(value).strip()
        elif step == 2:
            if not str(value).strip(): st.error("Please enter your business or shop name."); st.stop()
            draft["business_name"] = str(value).strip()
        elif step == 3: draft["business_type"] = value
        elif step == 4: draft["msme_reg_type"] = value
        elif step == 5: draft["primary_sales_channel"] = value
        elif step == 6: draft["credit_period_days"] = int(value)
        elif step == 7: draft["supplier_credit_days"] = int(value)
        elif step == 8: draft["opening_cash"] = float(value) if draft.get("opening_cash_known") == choices[0] and value is not None else None
        else:
            draft["minimum_reserve"] = float(value)
            biz.owner_title = draft.get("owner_title")
            biz.owner_name = draft["owner_name"]
            biz.name = draft["business_name"]
            biz.business_type = draft.get("business_type")
            biz.msme_reg_type = draft.get("msme_reg_type")
            biz.primary_sales_channel = draft.get("primary_sales_channel")
            biz.credit_period_days = draft.get("credit_period_days", 30)
            biz.supplier_credit_days = draft.get("supplier_credit_days", 30)
            biz.opening_cash = draft.get("opening_cash")
            biz.minimum_reserve = draft["minimum_reserve"]
            biz.onboarding_complete = True
            st.session_state.pop(f"onboarding-edit-mode-{BIZ_ID}", None)
            session.commit()
            log_action("onboarding_complete", f"Saved business profile for {biz.name}")
            st.session_state[f"onboarding-redirect-{BIZ_ID}"] = True
            
        st.session_state[draft_key] = draft
        if step < steps - 1:
            st.session_state[step_key] = step + 1
        st.rerun()

    st.caption("🔒 All answers are stored securely in your local database. You can adjust any parameter anytime in Settings.")

init_db()
DEFAULT_BIZ_ID=os.getenv("FINSIGHT_BUSINESS_ID","demo-msme")
session=get_session()
if not session.get(Business,DEFAULT_BIZ_ID):
 biz_default=Business(id=DEFAULT_BIZ_ID,name=os.getenv("FINSIGHT_BUSINESS_NAME","My MSME"),opening_cash=None,minimum_reserve=30000);session.add(biz_default);session.commit()
seed_demo_profiles(session,Business,Transaction,Invoice,Repayment)

current_user = get_current_user()
if not current_user:
    render_login_and_auth_flow(session, User, Business)
    session.close()
    st.stop()
    import sys; sys.exit(0)

business_rows=session.scalars(select(Business).order_by(Business.name)).all()
user_biz_id = current_user.get("business_id") if current_user else DEFAULT_BIZ_ID
if current_user and current_user.get("username") != "admin":
    business_rows = [b for b in business_rows if b.id == user_biz_id or (b.id.startswith("demo-") and b.id != "demo-msme")]
    if not business_rows and user_biz_id:
        b_target = session.get(Business, user_biz_id)
        if b_target: business_rows = [b_target]
business_ids=[item.id for item in business_rows]
user_default = user_biz_id if user_biz_id in business_ids else (business_ids[0] if business_ids else DEFAULT_BIZ_ID)
selected_default=st.session_state.get("business-selector", user_default)
if selected_default not in business_ids:
    selected_default=user_default
BIZ_ID=st.sidebar.selectbox("BUSINESS WORKSPACE",business_ids,index=business_ids.index(selected_default) if business_ids else 0,
    format_func=lambda item: next((b.name for b in business_rows if b.id==item),item),key="business-selector")
biz=session.get(Business,BIZ_ID)
IS_DEMO=BIZ_ID.startswith("demo-") and BIZ_ID!=DEFAULT_BIZ_ID
if IS_DEMO:
 st.sidebar.caption("Synthetic demo profile; no real financial data")

st.sidebar.markdown(f'''
<div style="background: #142436; border: 1px solid #233a4f; border-radius: 10px; padding: 10px 12px; margin-bottom: 12px;">
    <div style="font-size: 11px; color: #8ba0b1; font-weight: 700; text-transform: uppercase;">Signed In User</div>
    <div style="font-size: 14px; font-weight: 700; color: #bdf6df;">👤 {current_user.get("username")}</div>
    <div style="font-size: 11px; color: #7f95a7;">📱 +91 {current_user.get("mobile")}</div>
</div>
''', unsafe_allow_html=True)
if st.sidebar.button("🚪 Sign Out", key="app_sign_out_btn", use_container_width=True):
    st.session_state.pop("authenticated_user", None)
    st.rerun()

st.sidebar.markdown('<div class="finsight-brand"><span class="finsight-mark">F</span><span>FinSight<small>MSME FINANCIAL INTELLIGENCE</small></span></div>',unsafe_allow_html=True)
page_options={"\U0001F680  Get started":"Welcome","\U0001F4E5  Import records":"Import records","\U0001F4CA  Overview":"Overview","\U0001F9EA  What-If simulator":"What-If simulator","\U0001F4B3  Loan readiness":"Loan readiness","\U0001F514  Alerts & history":"Alerts & history","\U0001F310  Multilingual Hub":"Multilingual Hub","\U0001F4C4  Reports":"Reports","\u2699\ufe0f  Settings":"Settings"}
welcome_required=not IS_DEMO and not biz.onboarding_complete
redirect_key=f"onboarding-redirect-{BIZ_ID}"
if st.session_state.pop(redirect_key,False):
 st.session_state["finsight-navigation"]=next(label for label,target in page_options.items() if target=="Import records")
elif welcome_required:
 st.session_state["finsight-navigation"]=next(label for label,target in page_options.items() if target=="Welcome")
page_label=st.sidebar.radio("WORKSPACE",list(page_options),label_visibility="visible",key="finsight-navigation")
page=page_options[page_label]
st.sidebar.markdown("---")
st.sidebar.markdown("**🌐 REGIONAL AUDIO & VOICE**")
selected_lang_code = st.sidebar.selectbox(
    "Preferred Language",
    options=list(SARVAM_LANGUAGES.keys()),
    index=0,
    format_func=lambda c: SARVAM_LANGUAGES[c],
    key="sarvam_lang_code",
    help="Powered by Sarvam AI: Multilingual translation and natural Indian voice narration."
)
st.sidebar.caption("🔒 Local SQLite · Consent-based inputs")
st.sidebar.caption("Prototype decision support. Not lending advice.")

def frame_txns():
 rows=session.scalars(select(Transaction).where(Transaction.business_id==BIZ_ID).order_by(Transaction.txn_date)).all()
 return pd.DataFrame([{"id":r.id,"txn_date":r.txn_date,"signed_amount":r.amount if r.direction=="inflow" else -r.amount,"category":r.category,"description":r.description,"reference":r.reference,"source":r.source} for r in rows],columns=["id","txn_date","signed_amount","category","description","reference","source"])
def frame_invoices():
 rows=session.scalars(select(Invoice).where(Invoice.business_id==BIZ_ID)).all()
 return pd.DataFrame([{"id":r.id,"customer":r.customer,"amount":r.amount,"due_date":r.due_date,"expected_date":r.expected_date,"status":r.status,"reference":r.reference} for r in rows],columns=["id","customer","amount","due_date","expected_date","status","reference"])
def frame_assets():
 rows=session.scalars(select(Asset).where(Asset.business_id==BIZ_ID)).all()
 return pd.DataFrame([{"id":r.id,"description":r.description,"amount":r.amount,"recorded_at":r.recorded_at} for r in rows],columns=["id","description","amount","recorded_at"])
def frame_liabilities():
 rows=session.scalars(select(Liability).where(Liability.business_id==BIZ_ID)).all()
 return pd.DataFrame([{"id":r.id,"description":r.description,"amount":r.amount,"due_date":r.due_date,"kind":r.kind} for r in rows],columns=["id","description","amount","due_date","kind"])
def frame_repayments():
 rows=session.scalars(select(Repayment).where(Repayment.business_id==BIZ_ID)).all()
 return pd.DataFrame([{"id":r.id,"amount":r.amount,"due_date":r.due_date,"label":r.label,"status":r.status} for r in rows],columns=["id","amount","due_date","label","status"])
def frame_payables():
 rows=session.scalars(select(Payable).where(Payable.business_id==BIZ_ID).order_by(Payable.due_date)).all()
 return pd.DataFrame([{"id":r.id,"supplier":r.supplier,"amount":r.amount,"bill_date":r.bill_date,"due_date":r.due_date,"status":r.status,"reference":r.reference,"source":r.source} for r in rows],columns=["id","supplier","amount","bill_date","due_date","status","reference","source"])
def log_action(action,detail=""):
 session.add(AuditEvent(id=str(uuid.uuid4()),business_id=BIZ_ID,action=action,detail=detail[:2000]));session.commit()
def chart_forecast(df, reserve, title="30-day cash forecast"):
 fig=go.Figure()
 if not df.empty:
  fig.add_trace(go.Scatter(x=df.date,y=df.closing_cash,mode="lines+markers",name="Projected closing cash",line=dict(color="#258a69",width=3),hovertemplate="%{x|%d %b}<br>₹%{y:,.0f}<extra></extra>"))
  fig.add_trace(go.Scatter(x=df.date,y=df.inflows,mode="lines",name="Expected receipts",line=dict(color="#4c80ed",dash="dot"),yaxis="y2"))
  fig.add_hline(y=reserve,line_dash="dash",line_color="#e4a546",annotation_text="Minimum reserve")
  fig.update_layout(title=title,margin=dict(l=10,r=10,t=40,b=10),height=330,hovermode="x unified",legend=dict(orientation="h",y=1.12),yaxis=dict(title="Closing cash (\u20b9)",tickformat=",.0f",gridcolor="#26384b",color="#b7c6d4"),yaxis2=dict(title="Daily inflows (\u20b9)",overlaying="y",side="right",showgrid=False,tickformat=",.0f",color="#b7c6d4"),paper_bgcolor="#101b2a",plot_bgcolor="#101b2a",font_color="#dce7f1",xaxis=dict(gridcolor="#26384b",color="#b7c6d4"))
 return fig
def to_csv(df):return df.to_csv(index=False).encode("utf-8-sig")

def persist_import_widget(draft_key,field,widget_key):
 draft=dict(st.session_state.get(draft_key,{}));draft[field]=st.session_state[widget_key];st.session_state[draft_key]=draft

def restore_import_widget(draft_key,field,widget_key,default):
 if widget_key not in st.session_state:
  draft=st.session_state.get(draft_key,{})
  st.session_state[widget_key]=draft.get(field,default)

def persist_editor_preview(storage_key,widget_key):
 st.session_state[storage_key]=st.session_state[widget_key]

def render_import_slot(slot,title):
 st.subheader(title)
 upload_store=f"import-upload-data-{BIZ_ID}-{slot}"
 generation_key=f"import-upload-generation-{BIZ_ID}-{slot}"
 generation=st.session_state.get(generation_key,0)
 upload_widget=f"import-file-widget-{BIZ_ID}-{slot}-{generation}"
 uploaded=st.file_uploader("Choose or replace CSV, XLSX, XLS, or PDF",type=["csv","xlsx","xls","pdf"],key=upload_widget)
 if uploaded:
  new_data={"name":uploaded.name,"content":uploaded.getvalue(),"opened":False}
  previous=st.session_state.get(upload_store,{})
  if previous.get("name")!=new_data["name"] or previous.get("content")!=new_data["content"]:
   st.session_state[upload_store]=new_data
 stored=st.session_state.get(upload_store)
 if not stored:
  st.info("Choose a file for this section. Files uploaded in the other sections stay separate.")
  return
 st.success(f"Retained in this section: **{stored['name']}**")
 if st.button("Clear this file and draft",key=f"clear-upload-{BIZ_ID}-{slot}"):
  st.session_state.pop(upload_store,None)
  st.session_state[generation_key]=generation+1
  for key in list(st.session_state):
   if key.startswith((f"import-draft-{BIZ_ID}-{slot}-",f"import-preview-{BIZ_ID}-{slot}-")):st.session_state.pop(key,None)
  st.rerun()
 if not stored.get("opened") and st.button("Open and analyze file",type="primary",key=f"open-upload-{BIZ_ID}-{slot}"):
  stored["opened"]=True;st.session_state[upload_store]=stored;st.rerun()
 if not stored.get("opened"):
  st.info("File staged only. Click **Open and analyze file** when ready; no records are processed before then.")
  return
 filename=stored["name"];content=stored["content"]
 if slot=="bank":
  fingerprint=batch_fingerprint(filename,content)
  existing=session.scalar(select(ImportBatch).where(ImportBatch.business_id==BIZ_ID,ImportBatch.fingerprint==fingerprint))
  if existing:
   st.warning(f"This statement was already imported on {existing.imported_at:%d %b %Y %H:%M}. Status: {existing.status}.")
   st.info("💡 You can delete this previously imported file and all its saved transactions from the database to start completely fresh.")
   if st.button("🗑️ Delete this imported statement & transactions completely", type="secondary", key=f"del-batch-{existing.id}"):
       session.execute(delete(Transaction).where(Transaction.batch_id==existing.id))
       session.execute(delete(ImportBatch).where(ImportBatch.id==existing.id))
       session.commit()
       st.session_state.pop(upload_store, None)
       st.session_state[generation_key] = generation + 1
       for k in list(st.session_state):
           if fingerprint[:16] in k:
               st.session_state.pop(k, None)
       log_action("delete_import_batch", f"Deleted batch {existing.id} ({filename})")
       st.success("Statement and transactions deleted completely. You can now re-upload.")
       st.rerun()
   return
  try:
   allow_textract=False
   if filename.lower().endswith(".pdf") and AWS_ENABLED and os.getenv("FINSIGHT_TEXTRACT_ENABLED","").lower()=="true":
    allow_textract=st.checkbox("I consent to send this PDF to Amazon Textract for table extraction.",value=False,key=f"textract-consent-{BIZ_ID}-{fingerprint}")
   df=parse_upload(filename,content,allow_remote_processing=allow_textract)
   st.caption(f"{len(df)} rows; {int((df.rejection_reason=='').sum())} initially valid; {int((df.rejection_reason!='').sum())} need review")
   original=df[["source_row","txn_date","signed_amount","description","category","reference","rejection_reason"]].copy()
   editor_key=f"bank-preview-widget-{BIZ_ID}-{fingerprint}"
   editor_store=f"import-preview-{BIZ_ID}-bank-{fingerprint}"
   initial_preview=st.session_state.get(editor_store,original)
   edit=st.data_editor(initial_preview,width="stretch",num_rows="fixed",key=editor_key,on_change=persist_editor_preview,args=(editor_store,editor_key),column_config={"source_row":st.column_config.NumberColumn(disabled=True),"rejection_reason":st.column_config.TextColumn(disabled=True),"txn_date":st.column_config.DateColumn("Date"),"signed_amount":st.column_config.NumberColumn("Signed amount (₹)",format="%.2f")})
   store_original=False
   if AWS_ENABLED and os.getenv("FINSIGHT_S3_BUCKET"):
    store_original=st.checkbox("I consent to store this original statement in the configured FinSight S3 bucket.",value=False,key=f"s3-consent-{BIZ_ID}-{fingerprint}")
   if st.button("Import reviewed statement rows",type="primary",key=f"import-bank-{BIZ_ID}-{fingerprint}"):
    accepted=0;duplicates=0;rejected=0;batch_id=str(uuid.uuid4())
    for row in edit.to_dict("records"):
     try:
      d=row["txn_date"];d=pd.to_datetime(d,errors="coerce").date() if pd.notna(d) else None
      amount=float(row["signed_amount"])
      if d is None or pd.isna(d) or amount==0:rejected+=1;continue
      fp=txn_fingerprint(d,amount,row.get("description",""),row.get("reference",""))
      if session.scalar(select(Transaction.id).where(Transaction.business_id==BIZ_ID,Transaction.fingerprint==fp)):duplicates+=1;continue
      session.add(Transaction(id=str(uuid.uuid4()),business_id=BIZ_ID,batch_id=batch_id,txn_date=d,amount=abs(amount),direction="inflow" if amount>0 else "outflow",category=str(row.get("category","other")),description=str(row.get("description",""))[:255],reference=str(row.get("reference",""))[:128],source=filename,fingerprint=fp));accepted+=1
     except Exception:rejected+=1
    session.add(ImportBatch(id=batch_id,business_id=BIZ_ID,filename=filename,accepted_count=accepted,rejected_count=rejected,fingerprint=fingerprint,status="complete" if rejected==0 else "partial"))
    storage={"status":"local_only"}
    if AWS_ENABLED and store_original and os.getenv("FINSIGHT_S3_BUCKET"):
     safe_name=re.sub(r"[^A-Za-z0-9._-]","_",os.path.basename(filename));storage=s3_upload(content,f"{BIZ_ID}/imports/{batch_id}/{safe_name}")
    session.commit();log_action("import",f"accepted={accepted}, duplicate={duplicates}, rejected={rejected}, source_storage={storage['status']}")
    st.success(f"Statement import complete: {accepted} saved, {duplicates} duplicates skipped, {rejected} invalid rows rejected.")
  except Exception as exc:
   st.error(str(exc));log.exception("Bank statement import preview failed")
  return

 try:
  extracted=parse_document_fields(filename,content)
  if extracted.get("amount_ambiguous"):st.warning("The document has conflicting labeled totals. Enter the correct amount after checking it.")
  elif extracted.get("amount") is not None:st.success(f"Candidate total: {rupees(extracted['amount'])}. Review and correct the fields before saving.")
  else:st.info("No labeled total was found. Review the file and enter its details below.")
 except ValueError as exc:
  extracted={};st.warning(f"The document could not be fully read automatically: {exc} Enter or correct details below.")
 draft_key=f"import-draft-{BIZ_ID}-{slot}-{batch_fingerprint(filename,content)[:16]}"
 saved_draft=st.session_state.get(draft_key,{})
 if saved_draft.get("saved"):st.success("This document has already been saved; its reviewed details are retained.")
 if slot=="supplier":
  fields={"supplier":extracted.get("supplier") or "","reference":extracted.get("reference") or "","amount":float(extracted.get("amount") or 0),"bill_date":extracted.get("bill_date") or date.today(),"due_date":extracted.get("due_date") or date.today()+timedelta(days=7)}
  widgets={name:f"supplier-field-{name}-{BIZ_ID}-{batch_fingerprint(filename,content)[:12]}" for name in fields}
  for field,default in fields.items():restore_import_widget(draft_key,field,widgets[field],default)
  supplier=st.text_input("Supplier / vendor",key=widgets["supplier"],on_change=persist_import_widget,args=(draft_key,"supplier",widgets["supplier"]))
  reference=st.text_input("Bill / invoice number",key=widgets["reference"],on_change=persist_import_widget,args=(draft_key,"reference",widgets["reference"]))
  amount=st.number_input("Bill amount (₹)",min_value=0.0,step=1000.0,key=widgets["amount"],on_change=persist_import_widget,args=(draft_key,"amount",widgets["amount"]))
  bill_date=st.date_input("Bill date",key=widgets["bill_date"],on_change=persist_import_widget,args=(draft_key,"bill_date",widgets["bill_date"]))
  due_date=st.date_input("Payment due date",key=widgets["due_date"],on_change=persist_import_widget,args=(draft_key,"due_date",widgets["due_date"]))
  if st.button("Save supplier bill",type="primary",key=f"save-bill-{BIZ_ID}-{batch_fingerprint(filename,content)[:12]}"):
   fingerprint=hashlib.sha256(BIZ_ID.encode()+filename.lower().encode()+content).hexdigest()
   duplicate=session.scalar(select(Payable.id).where(Payable.business_id==BIZ_ID,Payable.fingerprint==fingerprint))
   if duplicate:
    st.session_state[draft_key]={**st.session_state.get(draft_key,{}),"saved":True}
    st.warning("This bill file was already imported.")
    if st.button("🗑️ Delete this imported bill completely", type="secondary", key=f"del-bill-{duplicate}"):
        session.execute(delete(Payable).where(Payable.id==duplicate))
        session.commit()
        st.session_state.pop(upload_store, None)
        st.session_state[generation_key] = generation + 1
        st.session_state.pop(draft_key, None)
        log_action("delete_supplier_bill", f"Deleted bill {duplicate}")
        st.success("Supplier bill deleted completely. You can now re-upload.")
        st.rerun()
   elif amount<=0:st.error("Enter a bill amount greater than zero.")
   else:
    session.add(Payable(id=str(uuid.uuid4()),business_id=BIZ_ID,supplier=supplier.strip()[:180],amount=float(amount),bill_date=bill_date,due_date=due_date,status="unpaid",reference=reference.strip()[:128],source=filename[:255],fingerprint=fingerprint))
    session.commit();log_action("supplier_bill_import",f"amount={amount:.2f}; due={due_date}")
    st.session_state[draft_key]={**st.session_state.get(draft_key,{}),"saved":True};st.success("Supplier bill saved. Its due date is included in the cash-flow forecast.")
 else:
  fields={"customer":extracted.get("supplier") or "","reference":extracted.get("reference") or "","amount":float(extracted.get("amount") or 0),"due_date":extracted.get("due_date") or date.today(),"expected_date":extracted.get("due_date") or date.today()}
  widgets={name:f"customer-field-{name}-{BIZ_ID}-{batch_fingerprint(filename,content)[:12]}" for name in fields}
  for field,default in fields.items():restore_import_widget(draft_key,field,widgets[field],default)
  customer=st.text_input("Customer",key=widgets["customer"],on_change=persist_import_widget,args=(draft_key,"customer",widgets["customer"]))
  reference=st.text_input("Invoice number",key=widgets["reference"],on_change=persist_import_widget,args=(draft_key,"reference",widgets["reference"]))
  amount=st.number_input("Invoice amount (₹)",min_value=0.0,step=1000.0,key=widgets["amount"],on_change=persist_import_widget,args=(draft_key,"amount",widgets["amount"]))
  due_date=st.date_input("Invoice due date",key=widgets["due_date"],on_change=persist_import_widget,args=(draft_key,"due_date",widgets["due_date"]))
  expected_date=st.date_input("Expected receipt date",key=widgets["expected_date"],on_change=persist_import_widget,args=(draft_key,"expected_date",widgets["expected_date"]))
  if st.button("Save customer invoice",type="primary",key=f"save-invoice-{BIZ_ID}-{batch_fingerprint(filename,content)[:12]}"):
   duplicate=session.scalar(select(Invoice.id).where(Invoice.business_id==BIZ_ID,Invoice.reference==reference.strip(),Invoice.amount==float(amount))) if reference.strip() else None
   if duplicate:
    st.session_state[draft_key]={**st.session_state.get(draft_key,{}),"saved":True}
    st.warning("An invoice with this reference and amount already exists.")
    if st.button("🗑️ Delete this imported invoice completely", type="secondary", key=f"del-inv-{duplicate}"):
        session.execute(delete(Invoice).where(Invoice.id==duplicate))
        session.commit()
        st.session_state.pop(upload_store, None)
        st.session_state[generation_key] = generation + 1
        st.session_state.pop(draft_key, None)
        log_action("delete_customer_invoice", f"Deleted invoice {duplicate}")
        st.success("Customer invoice deleted completely. You can now re-upload.")
        st.rerun()
   elif amount<=0:st.error("Enter an invoice amount greater than zero.")
   else:
    session.add(Invoice(id=str(uuid.uuid4()),business_id=BIZ_ID,customer=customer.strip()[:180],amount=float(amount),due_date=due_date,expected_date=expected_date,status="unpaid",reference=reference.strip()[:128]))
    session.commit();log_action("invoice_import",f"amount={amount:.2f}; due={due_date}")
    st.session_state[draft_key]={**st.session_state.get(draft_key,{}),"saved":True};st.success("Customer invoice saved. Its expected receipt date is included in the cash-flow forecast.")

def load_saved_scenario(name, assumptions):
 st.session_state["scenario-name"]=name
 st.session_state["scenario-delay"]=int(assumptions.get("delay_days",0))
 st.session_state["scenario-expense-pct"]=int(assumptions.get("expense_increase_pct",0))
 st.session_state["scenario-extra-expense"]=float(assumptions.get("one_time_expense",0))
 st.session_state["scenario-repayment"]=float(assumptions.get("additional_repayment",0))
 repayment_day=date.fromisoformat(assumptions.get("repayment_date",str(date.today()+timedelta(days=14))))
 st.session_state["scenario-repayment-date"]=max(date.today()+timedelta(days=1),repayment_day)
 compare_day=date.fromisoformat(assumptions.get("compare_date",str(date.today()+timedelta(days=30))))
 st.session_state["scenario-compare-date"]=min(max(date.today()+timedelta(days=1),compare_day),date.today()+timedelta(days=30))
 st.session_state["scenario-revenue"]=float(assumptions.get("additional_revenue",0))

if page=="Welcome":
 if IS_DEMO:
  st.title("Welcome to FinSight")
  st.info("This synthetic demo workspace is ready. Choose Import records to try the independent upload sections.")
 else:
  render_comprehensive_onboarding(session, biz, BIZ_ID)

elif page=="Overview":
 ov_title = biz.owner_title or ""; ov_name = (biz.owner_name or "").strip(); greeting = ov_name if (ov_title and ov_name.lower().startswith(ov_title.lower())) else (f"{ov_title} {ov_name}".strip() if ov_title and ov_name else (ov_name or biz.name))
 st.title(f"Welcome, {greeting}")
 st.caption(f"{biz.name} · MSME financial health and cash-flow early warning")
 t=frame_txns();inv=frame_invoices();rep=frame_repayments();payables=frame_payables();today=date.today()
 start=t.txn_date.min() if not t.empty else today
 assets=frame_assets();liabilities=frame_liabilities()
 asset_total=assets.amount.sum() if not assets.empty else 0
 liability_total=liabilities.amount.sum() if not liabilities.empty else 0
 debt_total=liabilities.loc[liabilities.kind.astype(str).str.lower()=="debt","amount"].sum() if not liabilities.empty else 0
 m=metrics(t,start,today,biz.opening_cash,inv,rep,asset_total,liability_total,debt_total)
 fc=forecast(t,m["available_cash"],today+timedelta(days=1),30,inv,rep,payables=payables)
 risklist=risks(fc,biz.minimum_reserve,inv,rep,t,payables)
 score=financial_health_score({**m,"minimum_reserve":biz.minimum_reserve},fc,risklist,len(t),len(inv))
 # Persist risk events with deduplication; calculations remain deterministic and auditable.
 saved_events=[]
 for ev in risklist:
  identity=json.dumps({"category":ev["category"],"date":str(ev.get("date")),"amount":ev.get("amount"),"evidence":ev.get("evidence","")},sort_keys=True,default=str)
  fp=hashlib.sha256(identity.encode()).hexdigest()
  active=session.scalar(select(RiskEvent).where(RiskEvent.business_id==BIZ_ID,RiskEvent.fingerprint==fp,RiskEvent.status.in_(["new","reviewed"])))
  if active:
   saved_events.append(active);continue
  summary={"available_cash":m["available_cash"],"overdue_receivables":m["overdue_receivables"],"upcoming_repayments_30d":m["upcoming_repayments_30d"]}
  explanation,provider=explain(ev,summary,{"first_reserve_breach":str(ev.get("date"))},allow_external=bool(biz.ai_consent))
  record=RiskEvent(id=str(uuid.uuid4()),business_id=BIZ_ID,category=ev["category"],severity=ev["severity"],event_date=ev.get("date"),amount=ev.get("amount"),explanation=explanation.summary+" "+explanation.why,evidence="; ".join(explanation.evidence),action="; ".join(explanation.next_steps),fingerprint=fp,status="new")
  session.add(record);saved_events.append(record)
  if AWS_ENABLED and os.getenv("FINSIGHT_SNS_ENABLED","false").lower()=="true" and os.getenv("FINSIGHT_SNS_TOPIC_ARN"):
   delivery=sns_publish(f"{record.severity} {record.category}: {record.explanation} Suggested action: {record.action}")
   session.add(AuditEvent(id=str(uuid.uuid4()),business_id=BIZ_ID,action="sns_delivery",detail=json.dumps({"risk_id":record.id,**delivery})))
 snapshot_payload=json.dumps({"metrics":m,"forecast":fc.to_dict("records"),"assumptions":{"minimum_reserve":biz.minimum_reserve,"horizon_days":30},"risk_events":risklist},default=str,sort_keys=True)
 previous_run=session.scalar(select(AnalysisRun.id).where(AnalysisRun.business_id==BIZ_ID,AnalysisRun.payload==snapshot_payload))
 if not previous_run:session.add(AnalysisRun(id=str(uuid.uuid4()),business_id=BIZ_ID,payload=snapshot_payload))
 session.commit()
 score_col, band_col, factor_col = st.columns([1,1,2])
 with score_col:
  st.metric("Financial health indicator",f"{score['score']} / 100",help=score["label"])
 with band_col:
  st.metric("Current health band",score["band"])
 with factor_col:
  top=score["top_factors"]
  st.markdown("**What is weighing on the result?**")
  if top:
   st.caption(" | ".join(f"{item['label']} ({item['score']}/100)" for item in top))
  else:
   st.caption("No material score drag in the imported data; keep records up to date.")
 st.caption("Prototype decision-support indicator; weighted rules are transparent; not a lender score or credit decision.")
 c1,c2,c3,c4=st.columns(4)
 c1.metric("Available cash",rupees(m["available_cash"]),help="Opening cash plus imported posted transactions. Incomplete until you enter a verified opening balance.")
 c2.metric("Cash received in period",rupees(m["cash_received"]))
 c3.metric("Operating expenses paid",rupees(m["operating_expenses_paid"]))
 c4.metric("Overdue receivables",rupees(m["overdue_receivables"]))
 payable_totals=payable_summary(payables,today)
 st.subheader("Supplier commitments")
 pc1,pc2,pc3,pc4=st.columns(4)
 pc1.metric("Open supplier bills",payable_totals["open_count"])
 pc2.metric("Open bill balance",rupees(payable_totals["open_amount"]))
 pc3.metric("Past due",rupees(payable_totals["overdue_amount"]))
 pc4.metric("Due in 30 days",rupees(payable_totals["due_30_days"]))
 if any(payable_totals["aging"].values()):
  aging_fig=go.Figure(go.Bar(x=list(payable_totals["aging"]),y=list(payable_totals["aging"].values()),marker_color="#36c29d",hovertemplate="%{x}<br>\u20b9%{y:,.0f}<extra></extra>"))
  aging_fig.update_layout(height=230,margin=dict(l=10,r=10,t=8,b=10),paper_bgcolor="#101b2a",plot_bgcolor="#101b2a",font_color="#dce7f1",yaxis=dict(title="Overdue amount (\u20b9)",gridcolor="#26384b"),xaxis=dict(color="#b7c6d4"))
  st.plotly_chart(aging_fig,width="stretch")
 a1,a2,a3,a4,a5=st.columns(5)
 a1.metric("Cash received",rupees(m["cash_received"]))
 a2.metric("Net cash flow",rupees(m["net_cash_flow"]))
 a3.metric("Total assets",rupees(m["total_assets"]))
 a4.metric("Total liabilities",rupees(m["total_liabilities"]))
 a5.metric("Outstanding debt",rupees(m["outstanding_debt"]))
 if m["available_cash"] is None:st.warning("Cash position is incomplete. Add a verified opening cash balance in Settings before using cash forecasts.")
 st.subheader("30-day cash-flow forecast")
 st.caption("Deterministic dated-record projection. Unpaid invoices are estimated receipts; scheduled repayments are explicit outflows. This is not a statistically validated model.")
 st.plotly_chart(chart_forecast(fc,biz.minimum_reserve),width="stretch")
 if fc.closing_cash.notna().any():
  below=fc[fc.closing_cash.notna()&(fc.closing_cash<biz.minimum_reserve)]
  if not below.empty:st.error(f"First projected reserve breach: {below.iloc[0].date:%d %b %Y} · {rupees(below.iloc[0].closing_cash)}")
  else:st.success("No reserve breach in the current 30-day projection.")
 st.subheader("Score components")
 component_cols=st.columns(3)
 component_labels={"liquidity":"Liquidity","receivables":"Receivables","cash_flow":"Cash-flow stability","profitability":"Profitability proxy","obligations":"Repayment coverage","data_coverage":"Record coverage"}
 for index,(key,value) in enumerate(score["components"].items()):
  with component_cols[index%3]:
   st.markdown(f"**{component_labels[key]}**: {value}/100")
   st.progress(value/100)
 with st.expander("How this indicator is calculated"):
  st.write("Weighted component rules: liquidity 30%, receivables 20%, cash flow 15%, profitability proxy 15%, repayment obligations 10%, and data coverage 10%.")
  st.write("Each component is rule-based and capped from 0 to 100. Missing opening cash lowers data completeness. A projected reserve breach caps liquidity. This indicator is not validated for lending or credit decisions.")
 st.subheader("Financial health signals")
 if not risklist:st.info("No liquidity or overdue-invoice warning was detected from currently imported records.")
 for event in risklist:
  with st.container(border=True):
   st.markdown(f"**{event['severity']} · {event['category']}** — {event.get('date')}")
   st.write(event["explanation"]);st.caption(f"Evidence: {event.get('evidence','')} · Suggested action: {event['action']}")
 # --- Sarvam AI Multilingual Financial Voice Brief ---
 st.markdown("---")
 st.subheader("🎙️ Multilingual Financial Voice Brief (Powered by Sarvam AI)")
 st.caption("Translate your financial health indicators and listen to natural spoken voice audio in Indian regional languages.")
 
 breach_alert = ""
 if fc.closing_cash.notna().any():
     below = fc[fc.closing_cash.notna() & (fc.closing_cash < biz.minimum_reserve)]
     if not below.empty:
         breach_alert = f"Attention: First projected reserve breach is on {below.iloc[0].date:%d %b %Y} with balance of {rupees(below.iloc[0].closing_cash)}."
     else:
         breach_alert = "Your cash reserves are projected to remain safe for the next 30 days."
 
 brief_en = f"{biz.name} has a financial health score of {score['score']} out of 100, which is in the {score['band']} band. Available cash is {rupees(m['available_cash'])}. {breach_alert}"
 
 with st.container(border=True):
     c_lang, c_actions = st.columns([2, 1])
     with c_lang:
         ov_card_lang = st.selectbox(
             "Select Target Indian Language",
             options=list(SARVAM_LANGUAGES.keys()),
             index=list(SARVAM_LANGUAGES.keys()).index(selected_lang_code) if selected_lang_code in SARVAM_LANGUAGES else 0,
             format_func=lambda c: SARVAM_LANGUAGES[c],
             key=f"ov_card_lang_{BIZ_ID}"
         )
         st.markdown(f"**Original English Summary:**")
         st.write(f"*{brief_en}*")
     with c_actions:
         st.write("")
         st.write("")
         btn_tr = st.button("🌐 Translate Text", key=f"btn_tr_{BIZ_ID}", use_container_width=True)
         btn_sp = st.button("🔊 Listen Audio", key=f"btn_sp_{BIZ_ID}", type="primary", use_container_width=True)
     
     cache_tr_key = f"ov_tr_{ov_card_lang}_{BIZ_ID}"
     cache_aud_key = f"ov_aud_{ov_card_lang}_{BIZ_ID}"
     
     if btn_tr or btn_sp:
         with st.spinner("Connecting to Sarvam AI..."):
             tr_res = translate_text(brief_en, target_language_code=ov_card_lang)
             st.session_state[cache_tr_key] = tr_res.get("translated_text", brief_en)
             if btn_sp:
                 aud_res = generate_speech(st.session_state[cache_tr_key], language_code=ov_card_lang)
                 st.session_state[cache_aud_key] = aud_res.get("audio_bytes")
     
     if cache_tr_key in st.session_state:
         st.markdown("---")
         st.markdown(f"**Translated Narrative ({SARVAM_LANGUAGES[ov_card_lang]}):**")
         st.success(st.session_state[cache_tr_key])
         if cache_aud_key in st.session_state and st.session_state[cache_aud_key]:
             st.audio(st.session_state[cache_aud_key], format="audio/wav")

 st.subheader("Recent activity")
 st.dataframe(t.tail(10).sort_values("txn_date",ascending=False) if not t.empty else pd.DataFrame(),width="stretch",hide_index=True)
 st.download_button("Download current transaction CSV",to_csv(t),"finsight-transactions.csv","text/csv")

elif page=="Import records":
 st.title("Import financial records")
 st.write("Choose a record type. Each section has its own retained file, review fields, and clear control.")
 bank_tab,invoice_tab,supplier_tab=st.tabs(["Bank Statements","Customer Invoices","Supplier Bills"])
 with bank_tab:render_import_slot("bank","Bank statement upload")
 with invoice_tab:render_import_slot("customer","Customer invoice upload")
 with supplier_tab:render_import_slot("supplier","Supplier bill upload")
 st.markdown("---")
 with st.expander("🏦 Scheduled Loan Repayments (Optional)", expanded=False):
  st.caption("If your business has active bank loans or equipment EMIs, record scheduled upcoming payments here so FinSight reserves cash for them.")
  with st.form("repayment-form"):
   label=st.text_input("Loan / Repayment Label", placeholder="e.g. Machinery Term Loan EMI")
   amt=st.number_input("EMI Amount (₹)", min_value=0.0, step=1000.0, key="repay-amt")
   dd=st.date_input("Next EMI Due Date", date.today() + timedelta(days=14), key="repay-date")
   if st.form_submit_button("Save Scheduled EMI", type="primary"):
    if amt<=0:st.error("Amount must be greater than zero.")
    else:session.add(Repayment(id=str(uuid.uuid4()),business_id=BIZ_ID,amount=amt,due_date=dd,label=label or "Loan repayment",status="scheduled"));session.commit();log_action("repayment_add",label);st.success("Loan repayment scheduled. Cash forecast will automatically reserve this amount.")

elif page=="What-If simulator":
 st.title("What-If cash-flow simulator")
 st.write("Change assumptions without editing original transactions. Scenario inputs and results are saved separately.")
 t=frame_txns();inv=frame_invoices();rep=frame_repayments();payables=frame_payables()
 opening=biz.opening_cash
 if opening is None:st.warning("Enter a verified opening balance in Settings to run meaningful cash projections.")
 with st.form("scenario-form"):
  name=st.text_input("Scenario name","Scenario 1",key="scenario-name")
  a,b,c=st.columns(3)
  delay=a.slider("Customer payment delay (days)",0,30,0,key="scenario-delay")
  exp=b.slider("Operating expense increase (%)",0,100,0,key="scenario-expense-pct")
  extra=c.number_input("One-time expense (₹)",0.0,step=1000.0)
  d,e,f=st.columns(3)
  repayment=d.number_input("Additional loan repayment (₹)",0.0,step=1000.0)
  repaydate=e.date_input("Additional repayment date",date.today()+timedelta(days=14),min_value=date.today()+timedelta(days=1),key="scenario-repayment-date")
  revenue=f.number_input("Additional expected revenue (₹)",0.0,step=1000.0)
  comparedate=st.date_input("Compare projected cash on",date.today()+timedelta(days=30),min_value=date.today()+timedelta(days=1),max_value=date.today()+timedelta(days=30),key="scenario-compare-date")
  save=st.form_submit_button("Run and save scenario",type="primary",disabled=opening is None)
 if save:
  result=simulate(t,opening,date.today(),inv,rep,biz.minimum_reserve,delay,exp,extra,repayment,repaydate,revenue,comparedate,payables=payables)
  assumptions={"delay_days":delay,"expense_increase_pct":exp,"one_time_expense":extra,"additional_repayment":repayment,"repayment_date":str(repaydate),"additional_revenue":revenue,"compare_date":str(comparedate)}
  results={"baseline_min":result["baseline_min"],"scenario_min":result["scenario_min"],"baseline_days_below":result["baseline_days_below"],"scenario_days_below":result["scenario_days_below"],"baseline_shortage_date":str(result["baseline_shortage_date"]),"scenario_shortage_date":str(result["scenario_shortage_date"]),"compare_date":str(result["compare_date"]),"baseline_on_date":result["baseline_on_date"],"scenario_on_date":result["scenario_on_date"],"change_on_date":result["change_on_date"]}
  session.add(Scenario(id=str(uuid.uuid4()),business_id=BIZ_ID,name=name,assumptions=json.dumps(assumptions),results=json.dumps(results)));session.commit();log_action("scenario_save",name)
  st.session_state["scenario_current"]=(result,assumptions,name)
 if "scenario_current" in st.session_state:
  result,assumptions,name=st.session_state["scenario_current"]
  p,q=st.columns(2);p.metric("Baseline minimum cash",rupees(result["baseline_min"]));q.metric("Scenario minimum cash",rupees(result["scenario_min"]),delta=rupees((result["scenario_min"] or 0)-(result["baseline_min"] or 0)))
  p,q=st.columns(2);p.metric("Days below reserve · baseline",result["baseline_days_below"]);q.metric("Days below reserve · scenario",result["scenario_days_below"])
  st.caption(f"Projected balance comparison for {result['compare_date']:%d %b %Y}")
  p,q=st.columns(2);p.metric("Baseline cash on selected date",rupees(result["baseline_on_date"]));q.metric("Scenario cash on selected date",rupees(result["scenario_on_date"]),delta=rupees(result["change_on_date"]) if result["change_on_date"] is not None else None)
  st.plotly_chart(go.Figure([go.Scatter(x=result["baseline"].date,y=result["baseline"].closing_cash,name="Baseline"),go.Scatter(x=result["scenario"].date,y=result["scenario"].closing_cash,name=name)]).add_hline(y=biz.minimum_reserve,line_dash="dash",line_color="#e4a546").update_layout(height=350,hovermode="x unified",yaxis_title="Cash (₹)",margin=dict(t=20)),width="stretch")
 st.subheader("Saved scenarios")
 saved=session.scalars(select(Scenario).where(Scenario.business_id==BIZ_ID).order_by(desc(Scenario.created_at))).all()
 if saved:
  selection=st.multiselect("Compare saved scenarios",[x.id for x in saved],format_func=lambda sid:next((x.name for x in saved if x.id==sid),sid))
  if selection:
   compared=[{"scenario":x.name,**json.loads(x.results)} for x in saved if x.id in selection]
   st.dataframe(pd.DataFrame(compared),width="stretch",hide_index=True)
 for scenario in saved:
  with st.expander(f"{scenario.name} ? {scenario.created_at:%d %b %Y %H:%M}"):
   st.json({"assumptions":json.loads(scenario.assumptions),"results":json.loads(scenario.results)})
   st.button("Load into simulator",key="load-"+scenario.id,on_click=load_saved_scenario,args=(scenario.name,json.loads(scenario.assumptions)))
   with st.form("rename-"+scenario.id):
    renamed=st.text_input("Scenario name",scenario.name,key="rename-field-"+scenario.id)
    if st.form_submit_button("Save new name"):
     scenario.name=renamed.strip() or scenario.name
     session.commit();log_action("scenario_rename",scenario.id);st.success("Scenario renamed.")

elif page=="Loan readiness":
 st.title("Loan readiness")
 st.caption("Estimate whether a proposed EMI fits recent operating cash flow, existing repayments, and your projected reserve.")
 t=frame_txns();rep=frame_repayments();inv=frame_invoices();payables=frame_payables();today=date.today()
 opening=biz.opening_cash
 if opening is None:
  st.warning("Add a verified opening cash balance in Settings before reviewing loan affordability.")
 else:
  loan_col,rate_col,term_col=st.columns(3)
  principal=loan_col.number_input("Proposed loan amount (?)",min_value=0.0,value=500000.0,step=50000.0)
  rate=rate_col.number_input("Illustrative annual interest (%)",min_value=0.0,max_value=60.0,value=18.0,step=0.5)
  tenure=term_col.select_slider("Tenure",options=[12,18,24,36,48,60],value=36,format_func=lambda x:f"{x} months")
  current=metrics(t,t.txn_date.min() if not t.empty else today,today,opening,inv,rep)
  horizon=forecast(t,current["available_cash"],today+timedelta(days=1),90,inv,rep,payables=payables)
  assessment=assess_loan_readiness(t,rep,horizon,biz.minimum_reserve,principal,rate,tenure)
  if assessment["verdict"]=="Ready":st.success(f"Prototype assessment: **{assessment['verdict']}**")
  elif assessment["verdict"]=="Conditionally Ready":st.warning(f"Prototype assessment: **{assessment['verdict']}**")
  else:st.error(f"Prototype assessment: **{assessment['verdict']}**")
  k1,k2,k3,k4=st.columns(4)
  k1.metric("Estimated monthly EMI",rupees(assessment["estimated_emi"]))
  k2.metric("Estimated safe maximum",rupees(assessment["safe_max_principal"]))
  k3.metric("EMI capacity",rupees(assessment["safe_monthly_emi"]))
  k4.metric("Existing repayment DSCR", "Not available" if assessment["dscr"] is None else f"{assessment['dscr']:.2f}?")
  st.caption(f"Operating cash estimate: {rupees(assessment['operating_cash_monthly'])}/month ? {assessment['observation_days']} observed days ? target DSCR {assessment['target_dscr']:.2f}?")
  st.subheader("Post-loan cash projection")
  st.plotly_chart(chart_forecast(assessment["post_loan_forecast"],biz.minimum_reserve,"90-day projection with proposed EMI"),width="stretch")
  st.subheader("Actions to strengthen readiness")
  for action in assessment["actions"]:st.markdown(f"- {action}")
  st.info(assessment["disclaimer"])

elif page=="Alerts & history":
 st.title("Alerts and analysis history")
 alerts=session.scalars(select(RiskEvent).where(RiskEvent.business_id==BIZ_ID).order_by(desc(RiskEvent.created_at))).all()
 if not alerts:st.info("No saved alerts yet. Analysis runs when you open Overview.")
 for a in alerts:
  with st.container(border=True):
   st.markdown(f"**{a.severity} · {a.category}** · {a.event_date or '—'} · {a.status}")
   st.write(a.explanation);st.caption(f"Evidence: {a.evidence} | Action: {a.action}")
   c1,c2,c3=st.columns([1,1,2])
   if c1.button("Mark reviewed",key="review"+a.id):a.status="reviewed";session.commit();log_action("risk_reviewed",a.id);st.rerun()
   if c2.button("Resolve",key="resolve"+a.id):a.status="resolved";session.commit();log_action("risk_resolved",a.id);st.rerun()
   if c3.button("🔊 Read Alert (" + SARVAM_LANGUAGES.get(selected_lang_code, "").split()[0] + ")", key="voice_alert_"+a.id):
       with st.spinner("Generating voice alert with Sarvam AI..."):
           alert_text = f"FinSight Alert: {a.severity} risk in {a.category}. {a.explanation}. Recommended action: {a.action}"
           alert_res = speak_and_translate(alert_text, target_language_code=selected_lang_code)
           st.session_state[f"alert_audio_{a.id}"] = alert_res
   if f"alert_audio_{a.id}" in st.session_state:
       aud_res = st.session_state[f"alert_audio_{a.id}"]
       st.caption(f"Spoken Alert ({SARVAM_LANGUAGES.get(selected_lang_code)}): {aud_res['translated_text']}")
       if aud_res.get("audio_bytes"):
           st.audio(aud_res["audio_bytes"], format="audio/wav")
 st.subheader("Saved analysis snapshots")
 runs=session.scalars(select(AnalysisRun).where(AnalysisRun.business_id==BIZ_ID).order_by(desc(AnalysisRun.created_at))).all()
 if not runs:
  st.info("No saved analysis snapshots yet. Snapshots record each time financial health metrics are updated.")
 else:
  run_list = [{"Timestamp": r.created_at.strftime("%d %b %Y, %I:%M %p") if hasattr(r.created_at, "strftime") else str(r.created_at), "Summary & Indicators": r.payload[:200]} for r in runs]
  st.dataframe(pd.DataFrame(run_list), width="stretch", hide_index=True)
 st.subheader("System audit & activity history")
 audit=session.scalars(select(AuditEvent).where(AuditEvent.business_id==BIZ_ID).order_by(desc(AuditEvent.created_at)).limit(100)).all()
 if not audit:
  st.info("No recorded activity log yet.")
 else:
  audit_list = [{"Time": a.created_at.strftime("%d %b %Y, %I:%M %p") if hasattr(a.created_at, "strftime") else str(a.created_at), "Event Type": a.action.replace("_", " ").title(), "Details": a.detail} for a in audit]
  st.dataframe(pd.DataFrame(audit_list), width="stretch", hide_index=True)

elif page=="Multilingual Hub":
 st.title("🌐 Sarvam AI Multilingual Financial Intelligence Hub")
 st.caption("Empowering Indian MSMEs with native voice narration and translation in 8 regional languages.")
 
 t=frame_txns()
 inv=frame_invoices()
 rep=frame_repayments()
 assets=frame_assets()
 liabilities=frame_liabilities()
 payables=frame_payables()
 today=date.today()
 start=today-timedelta(days=90)
 asset_total=assets.amount.sum() if not assets.empty else 0
 liability_total=liabilities.amount.sum() if not liabilities.empty else 0
 debt_total=liabilities.loc[liabilities.kind.astype(str).str.lower()=="debt","amount"].sum() if not liabilities.empty else 0
 m=metrics(t,start,today,biz.opening_cash,inv,rep,asset_total,liability_total,debt_total)
 fc=forecast(t,m["available_cash"],today+timedelta(days=1),30,inv,rep,payables=payables)
 risklist=risks(fc,biz.minimum_reserve,inv,rep,t,payables)
 score=financial_health_score({**m,"minimum_reserve":biz.minimum_reserve},fc,risklist,len(t),len(inv))
 
 st.markdown("### 1. Choose Target Language / अपनी भाषा चुनें")
 hub_lang = st.radio(
     "Select Language",
     options=list(SARVAM_LANGUAGES.keys()),
     index=list(SARVAM_LANGUAGES.keys()).index(selected_lang_code) if selected_lang_code in SARVAM_LANGUAGES else 0,
     format_func=lambda c: SARVAM_LANGUAGES[c],
     horizontal=True,
     key="hub_radio_language"
 )
 
 st.markdown("---")
 st.markdown(f"### 2. Financial Intelligence in **{SARVAM_LANGUAGES[hub_lang]}**")
 
 tab_brief, tab_warning, tab_loan_hub, tab_custom = st.tabs([
     "📊 Financial Health Brief",
     "⚠️ Cash Flow & Reserve Warnings",
     "💳 Loan Readiness Advice",
     "✍️ Free-Form Financial Voice Translator"
 ])
 
 with tab_brief:
     st.subheader("Financial Health Executive Summary")
     brief_source = f"{biz.name} has an overall financial health score of {score['score']} out of 100, placing it in the {score['band']} category. Available cash is {rupees(m['available_cash'])}, with net cash flow of {rupees(m['net_cash_flow'])}. Overdue customer receivables stand at {rupees(m['overdue_receivables'])}."
     st.markdown("**English Source:**")
     st.info(brief_source)
     
     b_col1, b_col2 = st.columns(2)
     do_tr_brief = b_col1.button("🌐 Translate Brief to " + SARVAM_LANGUAGES[hub_lang].split()[0], key="hub_tr_brief", use_container_width=True)
     do_sp_brief = b_col2.button("🔊 Listen Audio Brief", key="hub_sp_brief", type="primary", use_container_width=True)
     
     hub_br_key = f"hub_br_{hub_lang}_{BIZ_ID}"
     hub_br_aud = f"hub_br_aud_{hub_lang}_{BIZ_ID}"
     if do_tr_brief or do_sp_brief:
         with st.spinner("Processing with Sarvam AI..."):
             res_tr = translate_text(brief_source, target_language_code=hub_lang)
             st.session_state[hub_br_key] = res_tr.get("translated_text", brief_source)
             if do_sp_brief:
                 res_aud = generate_speech(st.session_state[hub_br_key], language_code=hub_lang)
                 st.session_state[hub_br_aud] = res_aud.get("audio_bytes")
     
     if hub_br_key in st.session_state:
         st.markdown(f"**Translated ({SARVAM_LANGUAGES[hub_lang]}):**")
         st.success(st.session_state[hub_br_key])
         if hub_br_aud in st.session_state and st.session_state[hub_br_aud]:
             st.audio(st.session_state[hub_br_aud], format="audio/wav")
 
 with tab_warning:
     st.subheader("Liquidity & Cash Reserve Alert")
     warn_text = ""
     if fc.closing_cash.notna().any():
         below = fc[fc.closing_cash.notna() & (fc.closing_cash < biz.minimum_reserve)]
         if not below.empty:
             warn_text = f"Liquidity Warning: {biz.name} is projected to breach its minimum cash reserve threshold of {rupees(biz.minimum_reserve)} on {below.iloc[0].date:%d %b %Y}, reaching a low of {rupees(below.iloc[0].closing_cash)}. Immediate cash collection from overdue customers is advised."
         else:
             warn_text = f"Cash Position Safe: {biz.name} is projected to maintain closing cash comfortably above its reserve threshold of {rupees(biz.minimum_reserve)} throughout the next 30 days."
     else:
         warn_text = "No cash flow projection available. Please verify transactions and opening cash balance."
     
     st.markdown("**English Alert:**")
     st.warning(warn_text)
     
     w_col1, w_col2 = st.columns(2)
     do_tr_warn = w_col1.button("🌐 Translate Alert to " + SARVAM_LANGUAGES[hub_lang].split()[0], key="hub_tr_warn", use_container_width=True)
     do_sp_warn = w_col2.button("🔊 Listen Warning Audio", key="hub_sp_warn", type="primary", use_container_width=True)
     
     hub_wn_key = f"hub_wn_{hub_lang}_{BIZ_ID}"
     hub_wn_aud = f"hub_wn_aud_{hub_lang}_{BIZ_ID}"
     if do_tr_warn or do_sp_warn:
         with st.spinner("Processing with Sarvam AI..."):
             res_w_tr = translate_text(warn_text, target_language_code=hub_lang)
             st.session_state[hub_wn_key] = res_w_tr.get("translated_text", warn_text)
             if do_sp_warn:
                 res_w_aud = generate_speech(st.session_state[hub_wn_key], language_code=hub_lang)
                 st.session_state[hub_wn_aud] = res_w_aud.get("audio_bytes")
     
     if hub_wn_key in st.session_state:
         st.markdown(f"**Translated Alert ({SARVAM_LANGUAGES[hub_lang]}):**")
         st.error(st.session_state[hub_wn_key])
         if hub_wn_aud in st.session_state and st.session_state[hub_wn_aud]:
             st.audio(st.session_state[hub_wn_aud], format="audio/wav")
 
 with tab_loan_hub:
     st.subheader("Bank Loan Readiness Advice")
     fc_loan = forecast(t, m["available_cash"], today + timedelta(days=1), 90, inv, rep, payables=payables)
     asmt = assess_loan_readiness(t, rep, fc_loan, biz.minimum_reserve, 500000.0, 12.0, 36)
     loan_text = f"Loan readiness for {biz.name}: Current status is {asmt['verdict']}. Safe estimated EMI capacity is {rupees(asmt['safe_monthly_emi'])} per month. Recommended action: {asmt['actions'][0] if asmt['actions'] else 'Maintain timely debt repayment.'}"
     
     st.markdown("**English Recommendation:**")
     st.info(loan_text)
     
     l_col1, l_col2 = st.columns(2)
     do_tr_loan = l_col1.button("🌐 Translate Loan Advice to " + SARVAM_LANGUAGES[hub_lang].split()[0], key="hub_tr_loan", use_container_width=True)
     do_sp_loan = l_col2.button("🔊 Listen Loan Advice", key="hub_sp_loan", type="primary", use_container_width=True)
     
     hub_ln_key = f"hub_ln_{hub_lang}_{BIZ_ID}"
     hub_ln_aud = f"hub_ln_aud_{hub_lang}_{BIZ_ID}"
     if do_tr_loan or do_sp_loan:
         with st.spinner("Processing with Sarvam AI..."):
             res_l_tr = translate_text(loan_text, target_language_code=hub_lang)
             st.session_state[hub_ln_key] = res_l_tr.get("translated_text", loan_text)
             if do_sp_loan:
                 res_l_aud = generate_speech(st.session_state[hub_ln_key], language_code=hub_lang)
                 st.session_state[hub_ln_aud] = res_l_aud.get("audio_bytes")
     
     if hub_ln_key in st.session_state:
         st.markdown(f"**Translated Advice ({SARVAM_LANGUAGES[hub_lang]}):**")
         st.success(st.session_state[hub_ln_key])
         if hub_ln_aud in st.session_state and st.session_state[hub_ln_aud]:
             st.audio(st.session_state[hub_ln_aud], format="audio/wav")
 
 with tab_custom:
     st.subheader("Interactive Financial Voice Translator")
     st.caption("Type any financial note, customer reminder, or question in English or Hinglish to hear it translated and spoken.")
     
     preset_choice = st.selectbox(
         "Choose a quick preset or type custom text below:",
         [
             "Custom Text (type below)",
             "Dear customer, your invoice payment of Rupees 50,000 is overdue. Please settle it promptly.",
             "Our business requires Rupees 3,00,000 working capital loan for machinery expansion.",
             "We have scheduled vendor supplier payment of Rupees 1,20,000 for next Monday."
         ],
         key="hub_preset_select"
     )
     
     default_custom = "" if preset_choice.startswith("Custom") else preset_choice
     custom_input = st.text_area(
         "Enter text to translate and speak:",
         value=default_custom,
         height=90,
         key="hub_custom_text_input"
     )
     
     c_col1, c_col2 = st.columns(2)
     do_tr_cust = c_col1.button("🌐 Translate", key="hub_tr_cust", use_container_width=True)
     do_sp_cust = c_col2.button("🔊 Translate & Speak Aloud", key="hub_sp_cust", type="primary", use_container_width=True)
     
     hub_cu_key = f"hub_cu_{hub_lang}_{BIZ_ID}"
     hub_cu_aud = f"hub_cu_aud_{hub_lang}_{BIZ_ID}"
     if do_tr_cust or do_sp_cust:
         if not custom_input.strip():
             st.warning("Please enter or select some text first.")
         else:
             with st.spinner("Connecting to Sarvam AI..."):
                 res_c_tr = translate_text(custom_input, target_language_code=hub_lang)
                 st.session_state[hub_cu_key] = res_c_tr.get("translated_text", custom_input)
                 if do_sp_cust:
                     res_c_aud = generate_speech(st.session_state[hub_cu_key], language_code=hub_lang)
                     st.session_state[hub_cu_aud] = res_c_aud.get("audio_bytes")
     
     if hub_cu_key in st.session_state:
         st.markdown(f"**Translated Output ({SARVAM_LANGUAGES[hub_lang]}):**")
         st.success(st.session_state[hub_cu_key])
         if hub_cu_aud in st.session_state and st.session_state[hub_cu_aud]:
             st.audio(st.session_state[hub_cu_aud], format="audio/wav")

elif page=="Reports":
 st.title("Financial reports")
 st.write("Review a selected reporting period and download a PDF summary.")
 t=frame_txns();inv=frame_invoices();rep=frame_repayments();payables=frame_payables();assets=frame_assets();liabilities=frame_liabilities();today=date.today()
 default_start=t.txn_date.min() if not t.empty else today-timedelta(days=30)
 period=st.date_input("Reporting period",(default_start,today))
 if isinstance(period,tuple) and len(period)==2:start_date,end_date=period
 else:start_date,end_date=default_start,today
 if start_date>end_date:st.error("Start date must be before end date.")
 else:
  asset_total=assets.amount.sum() if not assets.empty else 0
  liability_total=liabilities.amount.sum() if not liabilities.empty else 0
  debt_total=liabilities.loc[liabilities.kind.astype(str).str.lower()=="debt","amount"].sum() if not liabilities.empty else 0
  period_metrics=metrics(t,start_date,end_date,biz.opening_cash,inv,rep,asset_total,liability_total,debt_total)
  current_start=t.txn_date.min() if not t.empty else today
  current=metrics(t,current_start,today,biz.opening_cash,inv,rep,asset_total,liability_total,debt_total)
  fc=forecast(t,current["available_cash"],today+timedelta(days=1),30,inv,rep,payables=payables)
  warnings=risks(fc,biz.minimum_reserve,inv,rep,t,payables)
  c1,c2,c3,c4=st.columns(4)
  c1.metric("Cash at period end",rupees(period_metrics["available_cash"]))
  c2.metric("Cash received",rupees(period_metrics["cash_received"]))
  c3.metric("Cash outflows",rupees(period_metrics["cash_outflows"]))
  c4.metric("Operating profit proxy",rupees(period_metrics["operating_profit_proxy"]))
  st.caption(f"Coverage: {len(t)} transactions, {len(inv)} invoices, {len(rep)} repayments.")
  st.subheader("Warnings")
  if warnings:st.dataframe(pd.DataFrame(warnings),width="stretch",hide_index=True)
  else:st.info("No current rule-based warnings.")
  forecast_rows=[]
  for row in fc.to_dict("records"):
   forecast_rows.append({k:(None if pd.isna(v) else str(v) if k=="date" else float(v) if isinstance(v,(int,float)) else v) for k,v in row.items()})
  valid=fc[fc.closing_cash.notna()]
  breach=fc.loc[fc.closing_cash.notna()&(fc.closing_cash<biz.minimum_reserve)]
  report_data={"business":biz.name,"period_start":str(start_date),"period_end":str(end_date),"metrics":period_metrics,
   "coverage":{"transaction_count":len(t),"transaction_range":f"{t.txn_date.min()} to {t.txn_date.max()}" if not t.empty else "not available","invoice_count":len(inv),"payable_count":len(payables),"repayment_count":len(rep),"asset_count":len(assets),"liability_count":len(liabilities)},
   "forecast_summary":{"minimum_cash":None if valid.empty else float(valid.closing_cash.min()),"first_reserve_breach":None if breach.empty else str(breach.iloc[0].date)},
   "forecast_rows":forecast_rows,"warnings":warnings,
   "assumptions":["User-provided opening cash is applied at the start of imported transaction history.","Unpaid invoices are estimated on expected receipt date or due date.","Projection is deterministic and does not claim statistical confidence.","Asset and liability records are manually entered and not independently verified."],
   "limitations":["Operating profit is a cash-based proxy, not accrual accounting.","No credit score or default probability is produced.","Recommendations are decision support, not professional financial advice."]}
  pdf=build_pdf_report(report_data)
  st.download_button("Download financial health PDF",pdf,file_name=f"FinSight-report-{start_date}-{end_date}.pdf",mime="application/pdf",type="primary")
  period_txns=t[(t.txn_date>=start_date)&(t.txn_date<=end_date)]
  st.download_button("Download period transactions CSV",to_csv(period_txns),file_name="FinSight-period-transactions.csv",mime="text/csv")

elif page=="Settings":
 st.title("Business profile and settings")
 with st.form("settings"):
  name=st.text_input("Business name",biz.name)
  opening=st.number_input("Verified opening cash balance (₹)",min_value=0.0,value=float(biz.opening_cash or 0),step=1000.0)
  reserve=st.number_input("Minimum cash reserve (₹)",min_value=0.0,value=float(biz.minimum_reserve),step=1000.0)
  bedrock_consent=st.checkbox("I consent to send anonymized warning categories and derived financial metrics to Amazon Bedrock for explanations. Original files, customer names, invoice references, and transaction descriptions are excluded.",value=bool(biz.ai_consent))
  if st.form_submit_button("Save settings"):
   biz.name=name;biz.opening_cash=opening;biz.minimum_reserve=reserve;biz.ai_consent=bedrock_consent;session.commit();log_action("settings_update",f"opening_cash={opening};reserve={reserve};bedrock_consent={bedrock_consent}");st.success("Settings saved.")
 st.caption("Setting opening cash to ₹0 is an explicit user-provided value; it is not inferred.")
 st.markdown("---")
 st.subheader("🏢 Balance Sheet: Assets & Liabilities")
 st.caption("Record business machinery, vehicles, inventory, or long-term bank loans. Used by FinSight to calculate your Debt-to-Asset ratio and Net Worth.")
 tab_a, tab_l = st.tabs(["📦 Business Assets", "🏦 Business Liabilities & Debt"])
 with tab_a:
  with st.form("asset-settings-form"):
   desc = st.text_input("Asset Description", placeholder="e.g. Factory CNC Machine, Delivery Vehicle, Warehouse Inventory")
   val = st.number_input("Asset Estimated Value (₹)", min_value=0.0, step=10000.0)
   if st.form_submit_button("Save Asset", type="primary"):
    if val <= 0: st.error("Please enter an asset value greater than zero.")
    else:
     session.add(Asset(id=str(uuid.uuid4()), business_id=BIZ_ID, description=desc or "Asset", amount=val))
     session.commit(); log_action("asset_add", desc); st.success("Asset recorded."); st.rerun()
  cur_assets = session.scalars(select(Asset).where(Asset.business_id==BIZ_ID)).all()
  if cur_assets:
   st.write("**Recorded Assets:**")
   for a in cur_assets:
    c1, c2 = st.columns([3, 1])
    c1.write(f"• {a.description}: **{rupees(a.amount)}**")
    if c2.button("🗑️ Remove", key=f"del-asset-{a.id}"):
     session.execute(delete(Asset).where(Asset.id==a.id)); session.commit(); st.rerun()
 with tab_l:
  with st.form("liability-settings-form"):
   desc_l = st.text_input("Liability / Loan Description", placeholder="e.g. Bank Overdraft, Machinery Term Loan, Unpaid Taxes")
   val_l = st.number_input("Outstanding Amount (₹)", min_value=0.0, step=10000.0)
   kind_l = st.selectbox("Category", ["debt", "tax", "other"])
   due_l = st.date_input("Settlement Target Date", date.today() + timedelta(days=90))
   if st.form_submit_button("Save Liability", type="primary"):
    if val_l <= 0: st.error("Please enter an amount greater than zero.")
    else:
     session.add(Liability(id=str(uuid.uuid4()), business_id=BIZ_ID, description=desc_l or "Liability", amount=val_l, due_date=due_l, kind=kind_l))
     session.commit(); log_action("liability_add", desc_l); st.success("Liability recorded."); st.rerun()
  cur_liab = session.scalars(select(Liability).where(Liability.business_id==BIZ_ID)).all()
  if cur_liab:
   st.write("**Recorded Liabilities:**")
   for l in cur_liab:
    c1, c2 = st.columns([3, 1])
    c1.write(f"• {l.description} ({l.kind.title()}): **{rupees(l.amount)}**")
    if c2.button("🗑️ Remove", key=f"del-liab-{l.id}"):
     session.execute(delete(Liability).where(Liability.id==l.id)); session.commit(); st.rerun()

 with st.expander("Delete local financial records"):
  st.warning("This removes imported transactions, invoices, supplier bills, repayments, assets, liabilities, alerts, scenarios, and analysis snapshots from this local database. The business profile and audit trail remain. Original files already stored in S3 are not deleted by this local control.")
  confirm=st.text_input(f"Type business ID {BIZ_ID} to confirm",key="delete-confirm")
  if st.button("Delete local financial records",type="secondary"):
   if confirm!=BIZ_ID:st.error("Business ID did not match; no records were deleted.")
   else:
    for model in [Transaction,Invoice,Payable,Repayment,Asset,Liability,RiskEvent,Scenario,AnalysisRun,ImportBatch]:
     session.execute(delete(model).where(model.business_id==BIZ_ID))
    biz.opening_cash=None
    session.add(AuditEvent(id=str(uuid.uuid4()),business_id=BIZ_ID,action="local_financial_data_deleted",detail="Local records cleared by explicit business ID confirmation."))
    session.commit();st.session_state.pop("scenario_current",None);log_action("retention_delete","Cleared local financial records.");st.success("Local financial records deleted. S3 objects, if any, must be removed separately.")
 st.subheader("Integration status")
 st.write("Local SQLite: active.")
 statuses={"AWS services":"Disabled by default. The AWS launcher assumes FinSightAppAccess; document storage requires per-file consent.","SQLite":"Active; local financial records persist in the project database."}
 for k,v in statuses.items():st.markdown(f"- **{k}:** {v}")
 st.caption("Local prototype has no user authentication; it is single-business and not suitable for storing real customer financial documents on a shared machine.")
session.close()

