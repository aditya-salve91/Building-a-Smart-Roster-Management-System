"""Repeatable local seed command: python seed.py"""
from app.database import Base, engine, SessionLocal
from app.seed import seed_database


Base.metadata.create_all(bind=engine)
with SessionLocal() as db:
    seed_database(db)
print("DataStraw seed data loaded.")
