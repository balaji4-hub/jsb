"""Synthetic MSME profiles for demos and repeatable engine tests."""
from __future__ import annotations
from datetime import date, timedelta
from typing import Any


def demo_profiles(today: date | None = None) -> dict[str, dict[str, Any]]:
    today = today or date.today()
    def records(name: str, description: str, opening: float, reserve: float,
                inflow: float, outflow: float, repayment: float,
                receivable: float, overdue_days: int, expected_days: int) -> dict[str, Any]:
        txns=[]
        for index in range(4):
            txns.append({"date":today-timedelta(days=27-index*7),"amount":inflow/4,
                         "direction":"inflow","category":"customer receipt",
                         "description":f"Synthetic customer settlement {index+1}","reference":f"DEMO-R-{name}-{index+1}"})
        for index in range(4):
            txns.append({"date":today-timedelta(days=25-index*7),"amount":outflow/4,
                         "direction":"outflow","category":"supplier and operating expense",
                         "description":f"Synthetic operating payment {index+1}","reference":f"DEMO-P-{name}-{index+1}"})
        due=today-timedelta(days=overdue_days) if overdue_days else today+timedelta(days=10)
        invoice={"customer":"Sample customer","amount":receivable,"due_date":due,
                 "expected_date":today+timedelta(days=expected_days),"status":"unpaid",
                 "reference":f"DEMO-INV-{name.upper()}"}
        repayment={"amount":repayment,"due_date":today+timedelta(days=7),
                   "label":"Scheduled synthetic loan repayment","status":"scheduled"}
        return {"id":f"demo-{name}","name":name,"description":description,
                "opening_cash":opening,"minimum_reserve":reserve,"transactions":txns,
                "invoices":[invoice],"repayments":[repayment]}
    return {
        "healthy": records("Healthy Retail Co.","Steady receipts and comfortable repayment coverage.",
                            300000,30000,480000,360000,30000,70000,0,10),
        "cash_starved": records("Profitable but Cash-Starved Co.","Strong recorded sales, delayed collections and a near-term repayment.",
                                 250000,30000,800000,780000,255000,900000,18,25),
        "distressed": records("Distressed Workshop", "Low cash, overdue collections and repayment pressure.",
                               80000,30000,140000,220000,65000,300000,32,50),
    }


def seed_demo_profiles(session, Business, Transaction, Invoice, Repayment) -> None:
    """Insert each synthetic business once, preserving all existing records."""
    import hashlib
    import uuid
    for profile in demo_profiles().values():
        if session.get(Business, profile["id"]):
            continue
        session.add(Business(id=profile["id"],name=profile["name"],
                             opening_cash=profile["opening_cash"],
                             minimum_reserve=profile["minimum_reserve"],ai_consent=False))
        session.flush()
        for item in profile["transactions"]:
            amount=float(item["amount"])
            fingerprint=hashlib.sha256(
                f"{profile['id']}|{item['date']}|{amount}|{item['reference']}".encode()
            ).hexdigest()
            session.add(Transaction(id=str(uuid.uuid4()),business_id=profile["id"],
                txn_date=item["date"],amount=amount,direction=item["direction"],
                category=item["category"],description=item["description"],
                reference=item["reference"],source="synthetic-demo",fingerprint=fingerprint))
        for item in profile["invoices"]:
            session.add(Invoice(id=str(uuid.uuid4()),business_id=profile["id"],**item))
        for item in profile["repayments"]:
            session.add(Repayment(id=str(uuid.uuid4()),business_id=profile["id"],**item))
    session.commit()
