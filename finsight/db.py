from __future__ import annotations
import os
from pathlib import Path
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.orm import DeclarativeBase, sessionmaker
ROOT=Path(__file__).resolve().parent.parent
DB_URL=os.getenv("FINSIGHT_DATABASE_URL") or f"sqlite:///{ROOT/'finsight_local.db'}"
engine=create_engine(DB_URL,connect_args={"check_same_thread":False} if DB_URL.startswith("sqlite") else {},future=True)
SessionLocal=sessionmaker(bind=engine,autoflush=False,expire_on_commit=False)
class Base(DeclarativeBase): pass
def init_db():
 from . import models
 Base.metadata.create_all(engine)
 columns={column["name"] for column in inspect(engine).get_columns("businesses")}
 migrations={"ai_consent":"BOOLEAN NOT NULL DEFAULT false","owner_title":"VARCHAR(16)","owner_name":"VARCHAR(120)","business_type":"VARCHAR(60)","onboarding_complete":"BOOLEAN NOT NULL DEFAULT false","credit_period_days":"INTEGER DEFAULT 30","supplier_credit_days":"INTEGER DEFAULT 30","gstin":"VARCHAR(30)","msme_reg_type":"VARCHAR(30)","primary_sales_channel":"VARCHAR(50)"}
 for name,definition in migrations.items():
  if name not in columns:
   with engine.begin() as connection:
    connection.execute(text(f"ALTER TABLE businesses ADD COLUMN {name} {definition}"))
def get_session(): return SessionLocal()
