"""
Seed a starter corpus of policy templates so policy discovery isn't empty
on a fresh database.

Run with: uv run python scripts/seed_policies.py
"""
import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from pymongo import AsyncMongoClient
from qdrant_client import AsyncQdrantClient
from beanie import init_beanie

from app.config import settings
from app.models.notification import Notification
from app.models.policy import Template, PoStatus
from app.models.documentUploaded import ContractDocument
from app.models.user import User
from app.services.embedding import TextDocumentProcessor
from app.repositories.policy import TemplateRepository
from app.services.policy_access import SEED_CREATED_BY

from scripts.policy_seed_dz import ALGERIA_STARTER_POLICIES

POLICY_SEED_CORPUS = [
    {
        "name": "Qatar Data Protection Baseline",
        "country": "Qatar",
        "policy_type": "Data Protection",
        "description": "Baseline data protection requirements aligned with Qatar's Personal Data Privacy Protection Law.",
        "clauses": [
            {"title": "Consent for Processing", "text": "Personal data may only be processed with explicit, documented consent from the data subject, or another lawful basis recognized under Law No. 13 of 2016."},
            {"title": "Cross-Border Transfer", "text": "Personal data must not be transferred outside Qatar unless the receiving jurisdiction provides an adequate level of protection or appropriate safeguards are in place."},
            {"title": "Breach Notification", "text": "Any personal data breach likely to cause harm must be reported to the competent authority without undue delay."},
        ],
    },
    {
        "name": "Qatar Labor Standard Terms",
        "country": "Qatar",
        "policy_type": "Labor",
        "description": "Standard labor clauses reflecting Qatar Labour Law No. 14 of 2004 minimums.",
        "clauses": [
            {"title": "Working Hours", "text": "Standard working hours must not exceed 48 hours per week, or 36 hours per week during Ramadan, exclusive of rest periods."},
            {"title": "End of Service Gratuity", "text": "Employees completing at least one year of continuous service are entitled to end-of-service gratuity calculated per the Labour Law."},
        ],
    },
    {
        "name": "US Consumer Privacy Baseline",
        "country": "United States",
        "policy_type": "Data Protection",
        "description": "Baseline privacy clauses reflecting CCPA/CPRA-style consumer rights.",
        "clauses": [
            {"title": "Right to Know", "text": "Consumers have the right to request disclosure of the categories and specific pieces of personal information collected about them."},
            {"title": "Right to Delete", "text": "Consumers may request deletion of their personal information, subject to statutory exceptions."},
            {"title": "Sale of Data Opt-Out", "text": "Consumers must be given a clear mechanism to opt out of the sale or sharing of their personal information."},
        ],
    },
    {
        "name": "UK Data Protection Baseline",
        "country": "United Kingdom",
        "policy_type": "Data Protection",
        "description": "Baseline clauses aligned with UK GDPR and the Data Protection Act 2018.",
        "clauses": [
            {"title": "Lawful Basis", "text": "Processing of personal data must rely on one of the lawful bases set out in UK GDPR Article 6."},
            {"title": "Data Subject Rights", "text": "Data subjects must be able to exercise rights of access, rectification, erasure, and portability within one month of request."},
        ],
    },
    {
        "name": "Canada Employment Standard Terms",
        "country": "Canada",
        "policy_type": "Labor",
        "description": "Baseline employment clauses reflecting common Canadian federal/provincial employment standards.",
        "clauses": [
            {"title": "Notice of Termination", "text": "Written notice of termination, or pay in lieu, must be provided in accordance with applicable employment standards legislation."},
            {"title": "Vacation Entitlement", "text": "Employees are entitled to a minimum of two weeks paid vacation per year of employment, increasing with tenure."},
        ],
    },
    {
        "name": "Australia Financial Risk Controls",
        "country": "Australia",
        "policy_type": "Finance",
        "description": "Baseline financial risk and payment terms clauses for commercial contracts.",
        "clauses": [
            {"title": "Late Payment Interest", "text": "Overdue invoices accrue interest at the rate prescribed under the Penalty Interest Rates Act, calculated from the due date."},
            {"title": "Limitation of Liability", "text": "Aggregate liability under the contract must not exceed the total fees paid in the 12 months preceding the claim.", "numeric_limits": {"cap_months_of_fees": 12}},
        ],
    },
    {
        "name": "Germany Data Protection Baseline",
        "country": "Germany",
        "policy_type": "Data Protection",
        "description": "Baseline clauses aligned with the EU GDPR as implemented under the German BDSG.",
        "clauses": [
            {"title": "Data Processing Agreement", "text": "Any processor acting on behalf of the controller must be bound by a data processing agreement meeting Article 28 GDPR requirements."},
            {"title": "Data Protection Officer", "text": "Where required, a designated Data Protection Officer must be reachable by data subjects and supervisory authorities."},
        ],
    },
    {
        "name": "UAE Financial Risk Controls",
        "country": "United Arab Emirates",
        "policy_type": "Finance",
        "description": "Baseline financial and payment terms clauses for commercial contracts governed by UAE law.",
        "clauses": [
            {"title": "Payment Currency", "text": "All payments must be made in AED unless otherwise agreed in writing, with conversion at the Central Bank rate on the invoice date."},
            {"title": "Late Payment Penalty", "text": "Late payments accrue a penalty not exceeding the rate permitted under UAE Federal Law, applied from the due date until settlement."},
        ],
    },
]

POLICY_SEED_CORPUS = POLICY_SEED_CORPUS + ALGERIA_STARTER_POLICIES


async def seed_corpus(corpus=POLICY_SEED_CORPUS) -> tuple[int, int]:
    """Create each starter policy once: (created, skipped already there)."""
    created, skipped = 0, 0
    for entry in corpus:
        # Beanie ANDs the conditions it is given; `&` on two of them is not
        # supported and crashed the script.
        existing = await Template.find_one(Template.name == entry["name"], Template.country == entry["country"])
        if existing:
            skipped += 1
            continue

        template = Template(
            name=entry["name"],
            country=entry["country"],
            policy_type=entry["policy_type"],
            description=entry["description"],
            clauses=entry["clauses"],
            created_by=SEED_CREATED_BY,
            status=PoStatus.ACTIVE,
        )
        await TemplateRepository.create(template)
        created += 1
        print(f"Seeded: {entry['name']} ({entry['country']} / {entry['policy_type']})")

    return created, skipped


async def seed():
    mongo_client = AsyncMongoClient(settings.MONGO_URI)
    mongo_db = mongo_client[settings.MONGO_DB]
    await init_beanie(database=mongo_db, document_models=[Notification, Template, ContractDocument, User])

    qdrant_client = AsyncQdrantClient(url=settings.QDRANT_URL, port=6333)
    await TextDocumentProcessor.init(qdrant_client)

    created, skipped = await seed_corpus()
    print(f"\nDone. Created {created} template(s), skipped {skipped} already-seeded template(s).")


if __name__ == "__main__":
    asyncio.run(seed())
