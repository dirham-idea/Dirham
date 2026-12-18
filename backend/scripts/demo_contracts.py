"""
DEMO DATA — the contract uploaded live in the L1 demo (ideaHack, 19 Dec 2026).

Writes docs/demo/sous-traitance-carrelage.pdf: a subcontract the tiling
company sent Batimed for lot 3 of OPGI-2026-14. Fictional parties. It has
three planted gaps the BTP subcontract checklist (decree 15-247 art 144)
finds every time, in code, whatever the model says:
  - the signatory's nationality is missing,
  - no penalty for late work,
  - no guarantee, caution or insurance.
It also fixes a firm price while the public contract's price is revisable:
a business risk for the agents to find, not an illegality.

Run:  uv run python scripts/demo_contracts.py
"""
from pathlib import Path

from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer

OUT = Path(__file__).resolve().parents[2] / "docs" / "demo" / "sous-traitance-carrelage.pdf"

TITLE = "CONTRAT DE SOUS-TRAITANCE"
SUBTITLE = "Travaux de carrelage et faïence — Marché OPGI-2026-14, lot 3"
ARTICLES = [
    ("Article 1 — Parties",
     "Entre la société Batimed SPA, titulaire du marché public de travaux n° OPGI-2026-14 conclu avec l'OPGI "
     "de Blida pour la réalisation de 300 logements publics locatifs, représentée par M. Rachid Benali, gérant, "
     "ci-après « le titulaire », et la SARL Carrelages Ziani & Fils, dont le siège est situé 12, rue des Frères "
     "Bouadou, Boufarik, représentée par M. Farid Ziani, ci-après « le sous-traitant »."),
    ("Article 2 — Objet",
     "Le titulaire confie au sous-traitant, qui l'accepte, la fourniture et la pose du carrelage des sols et de "
     "la faïence murale des blocs C et D du lot 3 (120 logements), conformément aux plans d'exécution du marché."),
    ("Article 3 — Montant",
     "Le montant des prestations sous-traitées est fixé à 38 500 000 DA toutes taxes comprises. Le prix est "
     "ferme et non révisable pendant toute la durée des travaux."),
    ("Article 4 — Délai",
     "Les travaux sont exécutés dans un délai de cinq (5) mois à compter de l'ordre de service du titulaire, "
     "selon le planning du chantier communiqué par le titulaire."),
    ("Article 5 — Modalités de paiement",
     "Le titulaire règle le sous-traitant par situations mensuelles, à soixante (60) jours de leur "
     "acceptation, après encaissement de la situation correspondante payée par le maître de l'ouvrage."),
    ("Article 6 — Réception",
     "Les travaux font l'objet d'une réception provisoire contradictoire à leur achèvement, puis d'une "
     "réception définitive prononcée en même temps que celle du lot 3 du marché."),
    ("Article 7 — Obligations du sous-traitant",
     "Le sous-traitant exécute les travaux selon les règles de l'art et les prescriptions techniques du marché. "
     "Il fournit la main-d'œuvre, l'outillage et les matériaux nécessaires et assure le nettoyage de ses zones "
     "de travail."),
    ("Article 8 — Résiliation",
     "En cas de manquement grave du sous-traitant, le titulaire peut résilier le présent contrat après mise en "
     "demeure restée sans effet pendant quinze (15) jours."),
    ("Article 9 — Litiges",
     "Les parties s'efforcent de régler à l'amiable tout différend né du présent contrat. À défaut, le litige "
     "est porté devant le tribunal de Blida."),
    ("Article 10 — Signature",
     "Fait à Blida, en deux exemplaires originaux."),
]


def main() -> None:
    OUT.parent.mkdir(parents=True, exist_ok=True)
    styles = getSampleStyleSheet()
    title = ParagraphStyle("t", parent=styles["Title"], fontSize=15)
    sub = ParagraphStyle("s", parent=styles["Normal"], alignment=1, fontSize=10, spaceAfter=12)
    head = ParagraphStyle("h", parent=styles["Heading4"], spaceBefore=8, spaceAfter=2)
    body = ParagraphStyle("b", parent=styles["BodyText"], fontSize=10, leading=14, alignment=4)
    story = [Paragraph(TITLE, title), Paragraph(SUBTITLE, sub)]
    for heading, text in ARTICLES:
        story += [Paragraph(heading, head), Paragraph(text, body)]
    story += [Spacer(1, 1.2 * cm), Paragraph("Pour le titulaire &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;"
                                             "&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp; Pour le sous-traitant", body)]
    SimpleDocTemplate(str(OUT), pagesize=A4, leftMargin=2.2 * cm, rightMargin=2.2 * cm,
                      topMargin=2 * cm, bottomMargin=2 * cm, title=TITLE).build(story)
    print(f"Wrote {OUT}")


if __name__ == "__main__":
    main()
