"""Lawyer case types (Dirham Lawyer): what a case of each kind needs.

A case starts from the lawyer's first meeting with the client. Each type
says which facts to capture from that meeting, the step the law requires
before court, the documents the lawyer prepares (filled from the facts, in
code), and the deadlines to track.

Templates are fixed French text with `{{field}}` placeholders: the model
never writes a document, it only finds facts in the intake note. A deadline
carries the article it rests on and `verified`: False until a lawyer has
checked it against the Journal Officiel. The UI shows "to verify" for those.
"""
from dataclasses import dataclass, field
from typing import Optional


@dataclass(frozen=True)
class CaseField:
    key: str
    label: str
    label_ar: str
    # What the highlighter marks this fact as in the transcript.
    kind: str  # party | date | amount | place | claim | fact | reference
    required: bool = False


@dataclass(frozen=True)
class Section:
    heading: str
    text: str


@dataclass(frozen=True)
class DocumentTemplate:
    template_id: str
    title: str
    title_ar: str
    sections: tuple[Section, ...]


@dataclass(frozen=True)
class Deadline:
    deadline_id: str
    label: str
    # Counted from the date held in this field.
    from_field: str
    days: int = 0
    months: int = 0
    basis: str = ""
    verified: bool = False


@dataclass(frozen=True)
class CaseType:
    slug: str
    label: str
    label_ar: str
    law_domain: str  # a slug of app/law_corpus/domains.yaml
    description: str
    prerequisite: Optional[str]
    fields: tuple[CaseField, ...]
    documents: tuple[str, ...]
    deadlines: tuple[Deadline, ...] = field(default_factory=tuple)


# Facts every case captures, whatever its type.
COMMON_FIELDS: tuple[CaseField, ...] = (
    CaseField("client_name", "Client", "الموكل", "party", required=True),
    CaseField("client_address", "Adresse du client", "عنوان الموكل", "place"),
    CaseField("client_phone", "Téléphone du client", "هاتف الموكل", "reference"),
    CaseField("opponent_name", "Partie adverse", "الطرف الخصم", "party", required=True),
    CaseField("opponent_address", "Adresse de la partie adverse", "عنوان الخصم", "place"),
    CaseField("facts_summary", "Exposé des faits", "ملخص الوقائع", "fact", required=True),
    CaseField("client_request", "Demande du client", "طلب الموكل", "claim", required=True),
    # The city of the competent court: templates say "tribunal de {{court}}".
    CaseField("court", "Ville du tribunal compétent", "مقر المحكمة المختصة", "place"),
    CaseField("fee_amount", "Honoraires convenus (DA)", "الأتعاب المتفق عليها", "amount"),
)

# Documents every case gets when it is opened.
COMMON_DOCUMENTS: tuple[str, ...] = ("fiche_entretien", "convention_honoraires", "mandat")

_SIGN = "Fait à {{city}}, le {{today}}.\n\nMaître {{lawyer_name}}, avocat(e)"

TEMPLATES: dict[str, DocumentTemplate] = {t.template_id: t for t in (
    DocumentTemplate("fiche_entretien", "Fiche d'entretien", "بطاقة المقابلة", (
        Section("Client", "Nom : {{client_name}}\nAdresse : {{client_address}}\nTéléphone : {{client_phone}}"),
        Section("Partie adverse", "Nom : {{opponent_name}}\nAdresse : {{opponent_address}}"),
        Section("Nature de l'affaire", "{{case_type_label}}"),
        Section("Exposé des faits", "{{facts_summary}}"),
        Section("Demande du client", "{{client_request}}"),
        Section("Juridiction envisagée", "Tribunal de {{court}}"),
    )),
    DocumentTemplate("convention_honoraires", "Convention d'honoraires", "اتفاقية الأتعاب", (
        Section("Parties", "Entre Maître {{lawyer_name}}, avocat(e), d'une part,\net {{client_name}}, demeurant {{client_address}}, ci-après « le client », d'autre part."),
        Section("Article 1 — Objet", "Le client confie à l'avocat la défense de ses intérêts dans l'affaire l'opposant à {{opponent_name}} ({{case_type_label}})."),
        Section("Article 2 — Honoraires", "Les honoraires sont fixés d'un commun accord à {{fee_amount}} DA, hors frais de procédure, de signification et d'expertise."),
        Section("Article 3 — Paiement", "Les honoraires sont payables selon les modalités convenues entre les parties. Tout paiement donne lieu à un reçu."),
        Section("Signatures", _SIGN + "\n\nLe client : {{client_name}}"),
    )),
    DocumentTemplate("mandat", "Mandat de représentation", "وكالة", (
        Section("Mandant", "Je soussigné(e) {{client_name}}, demeurant {{client_address}},"),
        Section("Objet du mandat", "donne mandat à Maître {{lawyer_name}}, avocat(e), pour me représenter, m'assister et accomplir en mon nom tous actes de procédure dans l'affaire m'opposant à {{opponent_name}}, devant le tribunal de {{court}} et, le cas échéant, devant les juridictions d'appel et de cassation."),
        Section("Actes réservés", "Le désistement, l'acquiescement, la transaction et l'aveu ne peuvent être faits qu'avec mon accord écrit."),
        Section("Signature", "Fait à {{city}}, le {{today}}.\n\nLe mandant : {{client_name}}"),
    )),
    DocumentTemplate("mise_en_demeure", "Mise en demeure", "إعذار", (
        Section("Destinataire", "{{opponent_name}}\n{{opponent_address}}"),
        Section("Objet", "Mise en demeure — {{client_name}}"),
        Section("Corps", "Agissant pour le compte de {{client_name}}, je vous mets en demeure de {{client_request}}.\n\nRappel des faits : {{facts_summary}}\n\nÀ défaut d'exécution dans un délai de quinze (15) jours à compter de la réception de la présente, mon client se réserve le droit de saisir la juridiction compétente, sans autre avis."),
        Section("Signature", _SIGN),
    )),
    DocumentTemplate("requete_introductive", "Requête introductive d'instance", "عريضة افتتاح الدعوى", (
        Section("Juridiction", "À Monsieur le Président du tribunal de {{court}}"),
        Section("Demandeur", "{{client_name}}, demeurant {{client_address}}, ayant pour avocat Maître {{lawyer_name}}."),
        Section("Défendeur", "{{opponent_name}}, demeurant {{opponent_address}}."),
        Section("Exposé sommaire des faits", "{{facts_summary}}"),
        Section("Moyens", "[À compléter par l'avocat : fondements juridiques de la demande.]"),
        Section("Par ces motifs", "Plaise au tribunal de {{client_request}}."),
        Section("Pièces jointes", "Selon bordereau de communication de pièces annexé."),
        Section("Signature", _SIGN),
    )),
    DocumentTemplate("saisine_inspection", "Requête à l'inspection du travail (conciliation)", "عريضة إلى مفتشية العمل", (
        Section("Destinataire", "À Monsieur l'Inspecteur du travail territorialement compétent"),
        Section("Demandeur", "{{client_name}}, demeurant {{client_address}}, salarié(e) de {{opponent_name}} depuis le {{hire_date}} en qualité de {{job_title}}."),
        Section("Objet", "Demande de tentative de conciliation préalable devant le bureau de conciliation, conformément à la loi n° 90-04 relative au règlement des conflits individuels de travail."),
        Section("Exposé", "{{facts_summary}}\nDate de la rupture : {{dismissal_date}}. Salaire mensuel : {{monthly_salary}} DA."),
        Section("Demandes", "{{client_request}}"),
        Section("Signature", _SIGN),
    )),
    DocumentTemplate("requete_sociale", "Requête devant la section sociale", "عريضة أمام القسم الاجتماعي", (
        Section("Juridiction", "À Monsieur le Président de la section sociale du tribunal de {{court}}"),
        Section("Demandeur", "{{client_name}}, demeurant {{client_address}}."),
        Section("Défendeur", "{{opponent_name}}, employeur, sis {{opponent_address}}."),
        Section("Conciliation préalable", "Le bureau de conciliation a dressé un procès-verbal de non-conciliation le {{pv_non_conciliation_date}}, joint à la présente."),
        Section("Faits", "{{facts_summary}}\nEmbauche : {{hire_date}}. Poste : {{job_title}}. Rupture : {{dismissal_date}}. Salaire : {{monthly_salary}} DA."),
        Section("Par ces motifs", "Plaise au tribunal de {{client_request}}."),
        Section("Signature", _SIGN),
    )),
    DocumentTemplate("requete_divorce", "Requête en divorce / khol'", "عريضة طلاق / خلع", (
        Section("Juridiction", "À Madame / Monsieur le Juge aux affaires familiales du tribunal de {{court}}"),
        Section("Demandeur", "{{client_name}}, demeurant {{client_address}}."),
        Section("Défendeur", "{{opponent_name}}, demeurant {{opponent_address}}."),
        Section("Mariage", "Les parties se sont mariées le {{marriage_date}}. Enfants : {{children}}."),
        Section("Faits", "{{facts_summary}}"),
        Section("Demandes", "{{client_request}}\nGarde, pension alimentaire (nafaqa) et logement des enfants : à préciser."),
        Section("Pièces", "Acte de mariage, livret de famille, extraits de naissance des enfants."),
        Section("Signature", _SIGN),
    )),
    DocumentTemplate("plainte", "Plainte", "شكوى", (
        Section("Destinataire", "À Monsieur le Procureur de la République près le tribunal de {{court}}"),
        Section("Plaignant", "{{client_name}}, demeurant {{client_address}}, ayant pour avocat Maître {{lawyer_name}}."),
        Section("Mis en cause", "{{opponent_name}}, demeurant {{opponent_address}}."),
        Section("Faits", "Le {{offense_date}}, à {{offense_place}} : {{facts_summary}}"),
        Section("Demande", "{{client_request}}\nLe plaignant se réserve le droit de se constituer partie civile."),
        Section("Signature", _SIGN),
    )),
    DocumentTemplate("requete_administrative", "Requête devant le tribunal administratif", "عريضة أمام المحكمة الإدارية", (
        Section("Juridiction", "À Monsieur le Président du tribunal administratif de {{court}}"),
        Section("Requérant", "{{client_name}}, demeurant {{client_address}}."),
        Section("Administration défenderesse", "{{opponent_name}}."),
        Section("Décision attaquée", "{{contested_decision}}, notifiée le {{decision_notified_date}}."),
        Section("Faits", "{{facts_summary}}"),
        Section("Par ces motifs", "Plaise au tribunal de {{client_request}}."),
        Section("Signature", _SIGN),
    )),
)}


CASE_TYPES: dict[str, CaseType] = {c.slug: c for c in (
    CaseType(
        "civil", "Civil et commercial", "مدني وتجاري", "civil",
        "Créances, contrats, responsabilité, baux, litiges commerciaux.",
        "Mise en demeure de la partie adverse avant d'agir, le plus souvent.",
        (
            CaseField("amount_claimed", "Montant réclamé (DA)", "المبلغ المطالب به", "amount"),
            CaseField("contract_date", "Date du contrat", "تاريخ العقد", "date"),
            CaseField("judgment_notified_date", "Signification du jugement", "تاريخ تبليغ الحكم", "date"),
        ),
        ("mise_en_demeure", "requete_introductive"),
        (
            Deadline("appeal", "Appel", "judgment_notified_date", months=1,
                     basis="Loi 08-09 (CPCA), art. 336 : un mois à compter de la signification à personne"),
            Deadline("cassation", "Pourvoi en cassation", "judgment_notified_date", months=2,
                     basis="Loi 08-09 (CPCA), art. 354 : deux mois à compter de la signification", verified=True),
        ),
    ),
    CaseType(
        "labor", "Travail", "عمل", "labor",
        "Licenciement, salaires impayés, conflits individuels de travail.",
        "Tentative de conciliation obligatoire devant le bureau de conciliation (inspection du travail), loi 90-04.",
        (
            CaseField("hire_date", "Date d'embauche", "تاريخ التوظيف", "date"),
            CaseField("job_title", "Poste occupé", "المنصب", "fact"),
            CaseField("monthly_salary", "Salaire mensuel (DA)", "الأجر الشهري", "amount"),
            CaseField("dismissal_date", "Date de la rupture", "تاريخ إنهاء العلاقة", "date"),
            CaseField("pv_non_conciliation_date", "Date du PV de non-conciliation", "تاريخ محضر عدم المصالحة", "date"),
        ),
        ("saisine_inspection", "requete_sociale"),
        (
            Deadline("social_claim", "Saisine de la section sociale", "pv_non_conciliation_date", months=6,
                     basis="Loi 08-09 (CPCA), art. 504 : six mois à compter du PV de non-conciliation", verified=True),
        ),
    ),
    CaseType(
        "family", "Famille", "أحوال شخصية", "civil",
        "Divorce, khol', garde, pension alimentaire.",
        "Tentatives de conciliation par le juge (code de la famille, art. 49).",
        (
            CaseField("marriage_date", "Date du mariage", "تاريخ الزواج", "date"),
            CaseField("children", "Enfants (nombre, âges)", "الأولاد", "fact"),
            CaseField("divorce_kind", "Type de procédure", "نوع الدعوى", "claim"),
        ),
        ("requete_divorce",),
    ),
    CaseType(
        "criminal", "Pénal", "جزائي", "civil",
        "Plainte de la victime ou défense du mis en cause.",
        None,
        (
            CaseField("offense_date", "Date des faits", "تاريخ الوقائع", "date"),
            CaseField("offense_place", "Lieu des faits", "مكان الوقائع", "place"),
            CaseField("client_role", "Rôle du client (victime / mis en cause)", "صفة الموكل", "fact"),
            CaseField("detention", "Détention", "الحبس", "fact"),
            CaseField("case_number", "Numéro de dossier", "رقم الملف", "reference"),
        ),
        ("plainte",),
    ),
    CaseType(
        "administrative", "Administratif", "إداري", "civil",
        "Recours contre une décision de l'administration.",
        "Recours gracieux facultatif auprès de l'auteur de la décision (CPCA, art. 830).",
        (
            CaseField("contested_decision", "Décision attaquée", "القرار المطعون فيه", "reference"),
            CaseField("decision_notified_date", "Notification de la décision", "تاريخ تبليغ القرار", "date"),
        ),
        ("requete_administrative",),
        (
            Deadline("annulment", "Recours en annulation", "decision_notified_date", months=4,
                     basis="Loi 08-09 (CPCA), art. 829 : quatre mois à compter de la notification"),
        ),
    ),
)}

# Filled by the server when a document is rendered, never by the model.
SYSTEM_FIELDS = ("lawyer_name", "city", "today", "case_type_label")


def get_case_type(slug: Optional[str]) -> Optional[CaseType]:
    return CASE_TYPES.get(slug or "")


def fields_for(case_type: Optional[CaseType]) -> tuple[CaseField, ...]:
    return COMMON_FIELDS + (case_type.fields if case_type else ())


def documents_for(case_type: Optional[CaseType]) -> tuple[str, ...]:
    return COMMON_DOCUMENTS + (case_type.documents if case_type else ())


def catalog_payload() -> list[dict]:
    """The catalog as the API serves it."""
    return [
        {
            "slug": c.slug, "label": c.label, "label_ar": c.label_ar, "law_domain": c.law_domain,
            "description": c.description, "prerequisite": c.prerequisite,
            "fields": [f.__dict__ for f in fields_for(c)],
            "documents": [{"template_id": t, "title": TEMPLATES[t].title, "title_ar": TEMPLATES[t].title_ar}
                          for t in documents_for(c)],
            "deadlines": [d.__dict__ for d in c.deadlines],
        }
        for c in CASE_TYPES.values()
    ]
