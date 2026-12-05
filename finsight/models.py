from datetime import datetime, date
from sqlalchemy import String, Float, Date, DateTime, ForeignKey, Text, Index, Boolean
from sqlalchemy.orm import Mapped, mapped_column
from .db import Base
class User(Base):
 __tablename__="users"
 id:Mapped[str]=mapped_column(String(36),primary_key=True)
 username:Mapped[str]=mapped_column(String(80),unique=True,index=True)
 mobile:Mapped[str]=mapped_column(String(20),unique=True,index=True)
 password_hash:Mapped[str]=mapped_column(String(128))
 reset_pin:Mapped[str|None]=mapped_column(String(16),nullable=True)
 business_id:Mapped[str|None]=mapped_column(ForeignKey("businesses.id"),nullable=True)
 created_at:Mapped[datetime]=mapped_column(DateTime,default=datetime.utcnow)

class Business(Base):
 __tablename__="businesses"
 id:Mapped[str]=mapped_column(String(64),primary_key=True)
 name:Mapped[str]=mapped_column(String(180),default="My business")
 opening_cash:Mapped[float|None]=mapped_column(Float,nullable=True)
 minimum_reserve:Mapped[float]=mapped_column(Float,default=30000)
 ai_consent:Mapped[bool]=mapped_column(Boolean,default=False,nullable=False)
 owner_title:Mapped[str|None]=mapped_column(String(16),nullable=True)
 owner_name:Mapped[str|None]=mapped_column(String(120),nullable=True)
 business_type:Mapped[str|None]=mapped_column(String(60),nullable=True)
 onboarding_complete:Mapped[bool]=mapped_column(Boolean,default=False,nullable=False)
 credit_period_days:Mapped[int|None]=mapped_column(default=30)
 supplier_credit_days:Mapped[int|None]=mapped_column(default=30)
 gstin:Mapped[str|None]=mapped_column(String(30),nullable=True)
 msme_reg_type:Mapped[str|None]=mapped_column(String(30),nullable=True)
 primary_sales_channel:Mapped[str|None]=mapped_column(String(50),nullable=True)
 created_at:Mapped[datetime]=mapped_column(DateTime,default=datetime.utcnow)
class ImportBatch(Base):
 __tablename__="import_batches"
 id:Mapped[str]=mapped_column(String(36),primary_key=True)
 business_id:Mapped[str]=mapped_column(ForeignKey("businesses.id"),index=True)
 filename:Mapped[str]=mapped_column(String(255))
 imported_at:Mapped[datetime]=mapped_column(DateTime,default=datetime.utcnow)
 status:Mapped[str]=mapped_column(String(32),default="validated")
 accepted_count:Mapped[int]=mapped_column(default=0)
 rejected_count:Mapped[int]=mapped_column(default=0)
 fingerprint:Mapped[str]=mapped_column(String(64),index=True)
class Transaction(Base):
 __tablename__="transactions"
 id:Mapped[str]=mapped_column(String(36),primary_key=True)
 business_id:Mapped[str]=mapped_column(ForeignKey("businesses.id"),index=True)
 batch_id:Mapped[str|None]=mapped_column(ForeignKey("import_batches.id"),nullable=True)
 txn_date:Mapped[date]=mapped_column(Date,index=True)
 amount:Mapped[float]=mapped_column(Float)
 direction:Mapped[str]=mapped_column(String(16))
 category:Mapped[str]=mapped_column(String(80),default="other")
 description:Mapped[str]=mapped_column(String(255),default="")
 reference:Mapped[str]=mapped_column(String(128),default="")
 source:Mapped[str]=mapped_column(String(255),default="")
 fingerprint:Mapped[str]=mapped_column(String(64),index=True)
 __table_args__=(Index("ix_txn_business_date","business_id","txn_date"),)
class Invoice(Base):
 __tablename__="invoices"
 id:Mapped[str]=mapped_column(String(36),primary_key=True)
 business_id:Mapped[str]=mapped_column(ForeignKey("businesses.id"),index=True)
 customer:Mapped[str]=mapped_column(String(180),default="")
 amount:Mapped[float]=mapped_column(Float)
 due_date:Mapped[date]=mapped_column(Date,index=True)
 expected_date:Mapped[date|None]=mapped_column(Date,nullable=True)
 status:Mapped[str]=mapped_column(String(24),default="unpaid")
 reference:Mapped[str]=mapped_column(String(128),default="")
class Repayment(Base):
 __tablename__="repayments"
 id:Mapped[str]=mapped_column(String(36),primary_key=True)
 business_id:Mapped[str]=mapped_column(ForeignKey("businesses.id"),index=True)
 amount:Mapped[float]=mapped_column(Float)
 due_date:Mapped[date]=mapped_column(Date,index=True)
 label:Mapped[str]=mapped_column(String(180),default="Loan repayment")
 status:Mapped[str]=mapped_column(String(24),default="scheduled")
class AnalysisRun(Base):
 __tablename__="analysis_runs"
 id:Mapped[str]=mapped_column(String(36),primary_key=True)
 business_id:Mapped[str]=mapped_column(ForeignKey("businesses.id"),index=True)
 created_at:Mapped[datetime]=mapped_column(DateTime,default=datetime.utcnow)
 payload:Mapped[str]=mapped_column(Text)
class RiskEvent(Base):
 __tablename__="risk_events"
 id:Mapped[str]=mapped_column(String(36),primary_key=True)
 business_id:Mapped[str]=mapped_column(ForeignKey("businesses.id"),index=True)
 category:Mapped[str]=mapped_column(String(80))
 severity:Mapped[str]=mapped_column(String(16))
 event_date:Mapped[date|None]=mapped_column(Date,nullable=True)
 amount:Mapped[float|None]=mapped_column(Float,nullable=True)
 explanation:Mapped[str]=mapped_column(Text)
 evidence:Mapped[str]=mapped_column(Text,default="")
 action:Mapped[str]=mapped_column(Text,default="")
 status:Mapped[str]=mapped_column(String(16),default="new")
 fingerprint:Mapped[str]=mapped_column(String(64),index=True)
 created_at:Mapped[datetime]=mapped_column(DateTime,default=datetime.utcnow)
class Scenario(Base):
 __tablename__="scenarios"
 id:Mapped[str]=mapped_column(String(36),primary_key=True)
 business_id:Mapped[str]=mapped_column(ForeignKey("businesses.id"),index=True)
 name:Mapped[str]=mapped_column(String(180))
 assumptions:Mapped[str]=mapped_column(Text)
 results:Mapped[str]=mapped_column(Text)
 created_at:Mapped[datetime]=mapped_column(DateTime,default=datetime.utcnow)
class Asset(Base):
 __tablename__="assets"
 id:Mapped[str]=mapped_column(String(36),primary_key=True)
 business_id:Mapped[str]=mapped_column(ForeignKey("businesses.id"),index=True)
 description:Mapped[str]=mapped_column(String(180))
 amount:Mapped[float]=mapped_column(Float)
 recorded_at:Mapped[date]=mapped_column(Date,default=date.today)
class Liability(Base):
 __tablename__="liabilities"
 id:Mapped[str]=mapped_column(String(36),primary_key=True)
 business_id:Mapped[str]=mapped_column(ForeignKey("businesses.id"),index=True)
 description:Mapped[str]=mapped_column(String(180))
 amount:Mapped[float]=mapped_column(Float)
 due_date:Mapped[date|None]=mapped_column(Date,nullable=True)
 kind:Mapped[str]=mapped_column(String(32),default="debt")
class AuditEvent(Base):
 __tablename__="audit_events"
 id:Mapped[str]=mapped_column(String(36),primary_key=True)
 business_id:Mapped[str]=mapped_column(ForeignKey("businesses.id"),index=True)
 action:Mapped[str]=mapped_column(String(100))
 detail:Mapped[str]=mapped_column(Text,default="")
 created_at:Mapped[datetime]=mapped_column(DateTime,default=datetime.utcnow)

class Payable(Base):
 __tablename__="payables"
 id:Mapped[str]=mapped_column(String(36),primary_key=True)
 business_id:Mapped[str]=mapped_column(ForeignKey("businesses.id"),index=True)
 supplier:Mapped[str]=mapped_column(String(180),default="")
 amount:Mapped[float]=mapped_column(Float)
 bill_date:Mapped[date|None]=mapped_column(Date,nullable=True)
 due_date:Mapped[date]=mapped_column(Date,index=True)
 status:Mapped[str]=mapped_column(String(24),default="unpaid")
 reference:Mapped[str]=mapped_column(String(128),default="")
 source:Mapped[str]=mapped_column(String(255),default="")
 fingerprint:Mapped[str]=mapped_column(String(64),index=True)
 created_at:Mapped[datetime]=mapped_column(DateTime,default=datetime.utcnow)
 __table_args__=(Index("ix_payable_business_due","business_id","due_date"),)
