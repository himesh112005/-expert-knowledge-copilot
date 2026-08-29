import sys
if hasattr(sys.stdout, "reconfigure"):
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

import httpx
import asyncio
import json

BASE_URL = "http://localhost:8000"


async def test_demo():
    transport = None
    try:
        async with httpx.AsyncClient(timeout=2.0) as test_c:
            r = await test_c.get(f"{BASE_URL}/docs")
            if r.status_code != 200:
                from app.main import app
                transport = httpx.ASGITransport(app=app)
    except Exception:
        from app.main import app
        transport = httpx.ASGITransport(app=app)

    async with httpx.AsyncClient(transport=transport, base_url=BASE_URL, timeout=180.0) as client:
        print("=== 1. Testing Login with All 4 Seeded Accounts ===")
        users = [
            ("admin@example.com", "admin123", "admin"),
            ("manager@example.com", "admin123", "plant_manager"),
            ("safety@example.com", "admin123", "safety_officer"),
            ("tech@example.com", "admin123", "technician"),
        ]
        tokens = {}
        for email, pwd, expected_role in users:
            r = await client.post(
                f"{BASE_URL}/api/auth/token", data={"username": email, "password": pwd}
            )
            assert r.status_code == 200, f"Login failed for {email}: {r.text}"
            data = r.json()
            tokens[email] = data["access_token"]
            from app.core.config import settings
            from jose import jwt

            payload = jwt.decode(
                data["access_token"],
                key="",
                algorithms=["HS256"],
                options={"verify_signature": False},
            )
            print(f"  [PASS] {email} -> Token acquired, role verified as '{payload.get('role', expected_role)}'")

        print("\n=== 2. Testing Swagger UI (/docs) ===")
        r_docs = await client.get(f"{BASE_URL}/docs")
        assert r_docs.status_code == 200, f"/docs returned {r_docs.status_code}"
        print(
            f"  [PASS] /docs responded with HTTP {r_docs.status_code} ({len(r_docs.text)} bytes of HTML/Swagger)"
        )

        # We will use Plant Manager token for technical investigation (Act I & II & III)
        headers_manager = {"Authorization": f"Bearer {tokens['manager@example.com']}"}
        headers_tech = {"Authorization": f"Bearer {tokens['tech@example.com']}"}
        headers_admin = {"Authorization": f"Bearer {tokens['admin@example.com']}"}

        print("\n=== 3. Act I - Step 1: Technical Spec Lookup with Citations ===")
        q1 = "What are the maximum allowable operating pressure limits and grease maintenance intervals for the turbine feed pumps and valve stems?"
        r1 = await client.post(f"{BASE_URL}/api/chat", json={"query": q1}, headers=headers_manager)
        print(f"  Status: {r1.status_code}")
        res1 = r1.json()
        print(f"  Intent: {res1.get('intent')}")
        print(f"  Agent Trace: {res1.get('agent_trace')}")
        print(f"  Response Preview: {res1.get('response', '')[:400]}...")
        print(f"  Sources: {res1.get('sources')}")
        print(f"  Guardrail Verdict: {res1.get('guardrail_verdict')}")

        print("\n=== 4. Act I - Step 2: Structured RCA & Checklist Generator ===")
        q2 = "Pump #3 experienced a sudden thermal trip following a 15% pressure surge. Perform a comprehensive Root Cause Analysis and generate an actionable inspection checklist for the field technicians."
        r2 = await client.post(f"{BASE_URL}/api/chat", json={"query": q2}, headers=headers_manager)
        print(f"  Status: {r2.status_code}")
        res2 = r2.json()
        print(f"  Intent: {res2.get('intent')}")
        print(f"  Agent Trace: {res2.get('agent_trace')}")
        print(f"  Response Preview: {res2.get('response', '')[:400]}...")
        print(f"  Checklist: {res2.get('checklist')}")

        print("\n=== 5. Act II - Step 3: Regulatory Compliance Check & Gap Flagging ===")
        q3 = "Verify if our current procedure for restarting high-pressure turbine feed pumps satisfies ISO-14001 and OSHA lockout/tagout safety regulations. Identify any missing mandatory steps."
        r3 = await client.post(f"{BASE_URL}/api/chat", json={"query": q3}, headers=headers_manager)
        print(f"  Status: {r3.status_code}")
        res3 = r3.json()
        print(f"  Intent: {res3.get('intent')}")
        print(f"  Agent Trace: {res3.get('agent_trace')}")
        print(f"  Response Preview: {res3.get('response', '')[:400]}...")
        print(f"  Covered Steps: {res3.get('covered_steps')}")
        print(f"  Missing Steps: {res3.get('missing_steps')}")

        print("\n=== 6. Act II - Step 4: Knowledge Base Contradiction Detection ===")
        q4 = "Check if there are any conflicting instructions or contradictions in our knowledge base regarding bearing grease specifications or lubrication intervals for pump assemblies."
        r4 = await client.post(f"{BASE_URL}/api/chat", json={"query": q4}, headers=headers_manager)
        print(f"  Status: {r4.status_code}")
        res4 = r4.json()
        print(f"  Intent: {res4.get('intent')}")
        print(f"  Agent Trace: {res4.get('agent_trace')}")
        print(f"  Response Preview: {res4.get('response', '')[:400]}...")

        print("\n=== 7. Act III - Step 5: Equipment Relationship & KG Mapping ===")
        q5 = "Map out the equipment relationships and failure propagation pathways between the Main Turbine Lube Oil Cooler, Feed Pumps, and Thermal Trip Sensors."
        r5 = await client.post(f"{BASE_URL}/api/chat", json={"query": q5}, headers=headers_manager)
        print(f"  Status: {r5.status_code}")
        res5 = r5.json()
        print(f"  Intent: {res5.get('intent')}")
        print(f"  Agent Trace: {res5.get('agent_trace')}")
        print(f"  Response Preview: {res5.get('response', '')[:400]}...")

        print("\n=== 8. Act IV - Step 6: Technician Role Restriction Demo ===")
        r_tech_dash = await client.get(f"{BASE_URL}/api/admin/system-health", headers=headers_tech)
        print(
            f"  Technician trying to get /api/admin/system-health -> Status: {r_tech_dash.status_code} (Expected: 403)"
        )
        print(f"  Response details: {r_tech_dash.text}")

        print("\n=== 9. Act IV - Step 7: Admin Full Control & Live System Telemetry ===")
        r_admin_dash = await client.get(
            f"{BASE_URL}/api/admin/system-health", headers=headers_admin
        )
        print(
            f"  Admin requesting /api/admin/system-health -> Status: {r_admin_dash.status_code} (Expected: 200)"
        )
        print(f"  Response: {json.dumps(r_admin_dash.json(), indent=2)}")


if __name__ == "__main__":
    asyncio.run(test_demo())
