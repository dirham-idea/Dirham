"""FR-SIGN-02: a real, paginated PDF export of a contract — reportlab's
platypus flowables handle pagination automatically (a long clause list just
flows onto the next page), rather than a single unbroken page."""
import io

from reportlab.lib import colors
from reportlab.lib.pagesizes import LETTER
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import inch
from reportlab.platypus import Image, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from app.minio import DocumentBucket

_styles = getSampleStyleSheet()
_title_style = ParagraphStyle("ContractTitle", parent=_styles["Title"], fontSize=18)
_heading_style = ParagraphStyle("ClauseHeading", parent=_styles["Heading3"], spaceBefore=12)
_body_style = ParagraphStyle("ClauseBody", parent=_styles["BodyText"], spaceAfter=6)


def _escape(text: str) -> str:
    return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


async def generate_contract_pdf(contract) -> bytes:
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=LETTER,
        topMargin=0.75 * inch,
        bottomMargin=0.75 * inch,
    )

    story = [
        Paragraph(_escape(contract.file_name), _title_style),
        Spacer(1, 12),
        Table(
            [
                ["Status", contract.status.value.replace("_", " ").title()],
                ["Version", str(contract.version)],
                ["Category", contract.category or "—"],
            ],
            colWidths=[100, 350],
            style=TableStyle(
                [
                    ("FONTSIZE", (0, 0), (-1, -1), 9),
                    ("TEXTCOLOR", (0, 0), (0, -1), colors.grey),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
                ]
            ),
        ),
        Spacer(1, 20),
    ]

    if contract.clauses:
        for clause in contract.clauses:
            heading = clause.heading or f"Clause {clause.clause_id}"
            story.append(Paragraph(_escape(heading), _heading_style))
            body = clause.text or clause.content or ""
            story.append(Paragraph(_escape(body).replace("\n", "<br/>"), _body_style))
    elif contract.content:
        story.append(Paragraph(_escape(contract.content).replace("\n", "<br/>"), _body_style))
    else:
        story.append(Paragraph("No content available.", _body_style))

    if contract.signature:
        story.append(Spacer(1, 32))
        story.append(Paragraph("Signature", _heading_style))
        signature_bucket = DocumentBucket(file_prefix="signatures")
        image_bytes, _, _ = await signature_bucket.get(contract.signature.image_key)
        story.append(Image(io.BytesIO(image_bytes), width=200, height=80))
        story.append(
            Paragraph(
                f"Signed by {_escape(contract.signature.signer_name)} on "
                f"{contract.signature.signed_at.strftime('%B %d, %Y at %H:%M UTC')}",
                _body_style,
            )
        )

    doc.build(story)
    return buffer.getvalue()
