import asyncio
import os
import hashlib
import tempfile
from sqlalchemy import select
from app.core.database import AsyncSessionLocal
from app.models.document import Document
from app.models.user import User
from app.agents.ingest_agent import run_ingest


async def main():
    docs_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "sample_docs"))
    if not os.path.exists(docs_dir):
        docs_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), "sample_docs"))

    files = [
        ("valve_maintenance.docx", "maintenance"),
        ("pump_specs.pdf", "specifications"),
        ("memo_v1.txt", "memos"),
        ("memo_v2_updated.txt", "memos"),
        ("turbine_maintenance_guide.txt", "manuals"),
        ("turbine_maintenance_guide_rev4.txt", "manuals"),
    ]

    upload_dir = os.path.join(tempfile.gettempdir(), "ek_uploads")
    os.makedirs(upload_dir, exist_ok=True)

    async with AsyncSessionLocal() as db:
        for filename, category in files:
            src_path = os.path.join(docs_dir, filename)
            if not os.path.exists(src_path):
                print(f"File missing: {src_path}")
                continue
            with open(src_path, "rb") as f:
                content = f.read()
            c_hash = hashlib.sha256(content).hexdigest()

            dest_path = os.path.join(upload_dir, filename)
            with open(dest_path, "wb") as f:
                f.write(content)

            res_user = await db.execute(select(User).where(User.email == "admin@example.com"))
            admin_user = res_user.scalars().first()
            admin_id = admin_user.id if admin_user else 1

            res = await db.execute(
                select(Document).where(Document.filename == filename, Document.category == category)
            )
            doc = res.scalars().first()
            if not doc:
                doc = Document(
                    filename=filename,
                    category=category,
                    file_path=dest_path,
                    status="pending",
                    content_hash=c_hash,
                    uploaded_by=admin_id,
                )
                db.add(doc)
                await db.commit()
                await db.refresh(doc)
            else:
                doc.file_path = dest_path
                doc.status = "pending"
                doc.content_hash = c_hash
                doc.uploaded_by = admin_id
                await db.commit()
                await db.refresh(doc)

            print(f"Ingesting {filename} (ID={doc.id})...")
            # Run ingest synchronously
            res_dict = await run_ingest(doc.id, db)
            await db.refresh(doc)
            print(
                f"  -> status={doc.status}, chunks={res_dict.get('chunks', 'N/A')}, res={res_dict}"
            )

        # Final check
        print("\n--- Final Ingested Documents Table ---")
        all_docs = (await db.execute(select(Document))).scalars().all()
        for d in all_docs:
            print(f"ID={d.id} | Filename={d.filename} | Category={d.category} | Status={d.status}")


if __name__ == "__main__":
    asyncio.run(main())
