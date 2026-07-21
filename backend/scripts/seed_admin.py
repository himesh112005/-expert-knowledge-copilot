#!/usr/bin/env python3
"""
Seed Script — Creates default admin user if one doesn't already exist.
Reads credentials from environment variables ADMIN_EMAIL and ADMIN_PASSWORD
(falling back to settings / local dev default only if unset).
Usage: python -m scripts.seed_admin
"""

import asyncio
import os
import sys

# Ensure backend root is on sys.path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from sqlalchemy import select

from app.core.config import settings
from app.core.database import AsyncSessionLocal as async_session_factory
from app.core.security import get_password_hash
from app.models.user import User


async def seed_admin():
    admin_email = os.getenv("ADMIN_EMAIL", settings.ADMIN_EMAIL)
    admin_password = os.getenv("ADMIN_PASSWORD", settings.ADMIN_PASSWORD)

    async with async_session_factory() as db:
        result = await db.execute(select(User).where(User.email == admin_email))
        existing = result.scalars().first()
        if existing:
            if existing.role != "admin":
                existing.role = "admin"
                await db.commit()
                print(f"Updated existing user {admin_email} to role='admin'")
            else:
                print(f"Admin user {admin_email} already exists.")
        if not existing:
            admin_user = User(
                email=admin_email,
                hashed_password=get_password_hash(admin_password),
                role="admin",
            )
            db.add(admin_user)
            await db.commit()
            print(f"Created default admin user: {admin_email}")

        # Seed demo roles for live presentation
        demo_users = [
            ("manager@example.com", "plant_manager"),
            ("safety@example.com", "safety_officer"),
            ("tech@example.com", "technician"),
        ]
        for email, role in demo_users:
            res = await db.execute(select(User).where(User.email == email))
            u = res.scalars().first()
            if u:
                if u.role != role:
                    u.role = role
                    await db.commit()
            else:
                db.add(
                    User(
                        email=email,
                        hashed_password=get_password_hash(admin_password),
                        role=role,
                    )
                )
                await db.commit()
                print(f"Created demo user: {email} ({role})")


if __name__ == "__main__":
    asyncio.run(seed_admin())
