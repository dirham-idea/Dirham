"""Starter policies for Algerian organizations: company rules a legal or
finance team typically imposes on the contracts it signs. They are internal
rules, not law: the law itself is checked separately, from the Journal
officiel (app/law_corpus). Written in French, the language of most Algerian
contracts, so they match the clauses they are checked against."""

ALGERIA = "Algeria"


def _p(name, policy_type, description, clauses):
    return {"name": name, "country": ALGERIA, "policy_type": policy_type, "description": description,
            "clauses": [{"title": t, "text": x, **({"numeric_limits": n} if n else {})} for t, x, n in clauses]}


ALGERIA_STARTER_POLICIES = [
    _p("Algeria Payment Terms", "Finance",
       "Payment deadlines, currency and late-payment rules for commercial contracts.", [
           ("Délai de paiement", "Les factures sont payables dans un délai maximal de 60 jours à compter de leur réception. Tout délai supérieur doit être approuvé par la direction financière.", {"max_payment_days": 60}),
           ("Monnaie de paiement", "Les prix sont exprimés et payés en dinars algériens (DZD). Tout paiement en devises est soumis à la réglementation des changes et à l'accord préalable de la direction financière.", None),
           ("Intérêts de retard", "Tout retard de paiement ouvre droit à des pénalités de retard plafonnées à 10 % du montant de la facture concernée.", {"max_late_penalty_percent": 10}),
           ("Avance", "Toute avance versée au cocontractant est plafonnée à 15 % du montant du contrat et doit être couverte par une caution de restitution d'avance bancaire.", {"max_advance_percent": 15}),
       ]),
    _p("Algeria Liability and Penalties Cap", "Risk Management",
       "Caps on liability and contractual penalties the company accepts.", [
           ("Plafond de responsabilité", "La responsabilité totale de la société au titre du contrat est plafonnée au montant total du contrat. Toute responsabilité illimitée est interdite.", {"cap_percent_of_contract": 100}),
           ("Pénalités de retard", "Les pénalités de retard à la charge de la société sont plafonnées à 10 % du montant du contrat.", {"max_delay_penalty_percent": 10}),
           ("Dommages indirects", "La société n'est jamais responsable des dommages indirects, notamment la perte de chiffre d'affaires, de bénéfices ou de clientèle.", None),
           ("Force majeure", "Le contrat doit contenir une clause de force majeure exonérant les parties pendant la durée de l'événement, avec notification écrite dans les 15 jours.", {"max_notice_days": 15}),
       ]),
    _p("Algeria Bank Guarantees", "Finance",
       "Guarantees required from suppliers and contractors.", [
           ("Caution de bonne exécution", "Tout marché ou contrat de travaux ou de fournitures supérieur à 10 000 000 DZD exige une caution de bonne exécution comprise entre 5 % et 10 % du montant du contrat, émise par une banque agréée en Algérie.", {"min_percent": 5, "max_percent": 10}),
           ("Retenue de garantie", "Une retenue de garantie de 5 % est appliquée sur chaque paiement jusqu'à la réception définitive.", {"retention_percent": 5}),
           ("Mainlevée", "La caution de bonne exécution n'est libérée qu'après la réception définitive et la levée de toutes les réserves.", None),
       ]),
    _p("Algeria Public Procurement Bids", "Procurement",
       "Internal rules before bidding on a public tender (marché public).", [
           ("Dossier de soumission complet", "Aucune offre n'est déposée tant que chaque pièce exigée par le cahier des charges (déclaration de candidature, déclaration de probité, caution de soumission, références) n'a pas été vérifiée par le service juridique.", None),
           ("Validité des offres", "La durée de validité de l'offre ne doit pas dépasser la durée fixée par le cahier des charges ; à défaut, elle est limitée à 90 jours.", {"max_validity_days": 90}),
           ("Délais d'exécution", "Le délai d'exécution proposé doit être validé par la direction technique et assorti d'un planning ; aucun délai irréaliste n'est accepté pour remporter le marché.", None),
           ("Révision des prix", "Pour tout marché d'une durée supérieure à 12 mois, une clause de révision ou d'actualisation des prix doit être prévue.", {"min_duration_months": 12}),
       ]),
    _p("Algeria Supplier Contracts", "Vendor Management",
       "Minimum terms required in every supplier contract.", [
           ("Identification du fournisseur", "Le fournisseur doit fournir son registre de commerce, son NIF, son NIS et une attestation de mise à jour fiscale et parafiscale (CNAS, CASNOS) en cours de validité.", None),
           ("Conformité des livraisons", "Toute livraison non conforme peut être refusée dans un délai de 8 jours après réception, aux frais du fournisseur.", {"max_days": 8}),
           ("Garantie des produits", "Les produits sont garantis contre tout vice pendant au moins 12 mois à compter de la réception.", {"min_warranty_months": 12}),
           ("Sous-traitance", "Toute sous-traitance par le fournisseur est soumise à l'accord écrit préalable de la société.", None),
       ]),
    _p("Algeria Construction Subcontracting", "Risk Management",
       "Rules for subcontracting construction works (BTP).", [
           ("Agrément du sous-traitant", "Tout sous-traitant doit être agréé par écrit par le maître de l'ouvrage avant le début des travaux et disposer d'une qualification professionnelle adaptée.", None),
           ("Assurance décennale", "Le sous-traitant doit justifier d'une assurance responsabilité civile professionnelle et, pour les travaux de bâtiment, d'une assurance couvrant la responsabilité décennale.", None),
           ("Hygiène et sécurité sur chantier", "Le sous-traitant respecte le plan d'hygiène et de sécurité du chantier ; tout manquement grave autorise la suspension immédiate des travaux à ses frais.", None),
           ("Paiement du sous-traitant", "Les situations de travaux du sous-traitant sont payées dans un délai maximal de 45 jours après leur validation.", {"max_payment_days": 45}),
       ]),
    _p("Algeria Commercial Lease", "Real Estate",
       "Rules for leasing commercial premises (bail commercial).", [
           ("Forme et enregistrement", "Le bail commercial est conclu par acte authentique devant notaire ; tout bail sous seing privé est refusé.", None),
           ("Durée", "La durée du bail est d'au moins 3 ans pour sécuriser l'exploitation ; toute durée plus courte doit être approuvée par la direction générale.", {"min_duration_years": 3}),
           ("Loyer et révision", "Toute révision du loyer est plafonnée à 5 % par an et doit être prévue au contrat.", {"max_rent_increase_percent": 5}),
           ("Dépôt de garantie", "Le dépôt de garantie ne dépasse pas trois mois de loyer.", {"max_months_of_rent": 3}),
       ]),
    _p("Algeria Employment Contracts", "Employment & Labor",
       "Company rules for employment contracts, in line with Law 90-11 on labor relations.", [
           ("Contrat écrit", "Tout recrutement fait l'objet d'un contrat de travail écrit précisant le poste, la classification, la rémunération et le lieu de travail.", None),
           ("Période d'essai", "La période d'essai ne dépasse pas 6 mois, ou 12 mois pour les postes de haute qualification.", {"max_trial_months": 6}),
           ("Contrat à durée déterminée", "Un contrat à durée déterminée n'est conclu que dans les cas prévus par la loi et doit indiquer le motif et la durée.", None),
           ("Affiliation sociale", "Tout salarié est déclaré à la CNAS dès son recrutement.", None),
           ("Clause de non-concurrence", "Toute clause de non-concurrence est limitée dans le temps (12 mois au plus) et dans l'espace, et doit être approuvée par la direction des ressources humaines.", {"max_months": 12}),
       ]),
    _p("Algeria Personal Data Processing", "Data Protection",
       "Rules for contracts that involve personal data, in line with Law 18-07.", [
           ("Finalité et minimisation", "Le contrat précise la finalité du traitement ; seules les données strictement nécessaires sont collectées.", None),
           ("Sous-traitant de données", "Tout prestataire traitant des données personnelles pour le compte de la société s'engage par écrit à n'agir que sur instruction, à garantir la sécurité et la confidentialité des données, et à les restituer ou les détruire en fin de contrat.", None),
           ("Transfert à l'étranger", "Aucun transfert de données personnelles hors d'Algérie n'est autorisé sans l'autorisation préalable de l'autorité nationale de protection des données personnelles.", None),
           ("Violation de données", "Le prestataire notifie à la société toute violation de données dans un délai de 24 heures.", {"max_notice_hours": 24}),
       ]),
    _p("Algeria Confidentiality", "Risk Management",
       "Confidentiality terms required in contracts and NDAs.", [
           ("Durée de confidentialité", "L'obligation de confidentialité survit au moins 5 ans après la fin du contrat.", {"min_years": 5}),
           ("Informations exclues", "Sont seules exclues les informations publiques, déjà connues du destinataire ou exigées par une autorité judiciaire ou administrative.", None),
           ("Restitution", "En fin de contrat, toutes les informations confidentielles sont restituées ou détruites, avec attestation écrite.", None),
       ]),
    _p("Algeria Anti-Corruption", "Anti-Bribery & Corruption",
       "Integrity clauses, in line with Law 06-01 on preventing and fighting corruption.", [
           ("Déclaration de probité", "Le cocontractant déclare n'avoir offert ni promis aucun avantage indu pour obtenir le contrat.", None),
           ("Interdiction des commissions occultes", "Toute commission versée à un intermédiaire doit être prévue au contrat, justifiée par un service réel et déclarée.", None),
           ("Résiliation pour corruption", "Tout acte de corruption avéré autorise la résiliation immédiate du contrat aux torts exclusifs du cocontractant, sans indemnité.", None),
       ]),
    _p("Algeria Anti-Money Laundering", "Anti-Money Laundering",
       "Due-diligence rules, in line with Law 05-01 on money laundering and terrorist financing.", [
           ("Connaissance du cocontractant", "Avant toute signature, l'identité du cocontractant et de ses bénéficiaires effectifs est vérifiée sur pièces.", None),
           ("Paiements en espèces", "Aucun paiement en espèces n'est accepté au-delà du seuil fixé par la réglementation ; les paiements passent par les circuits bancaires.", None),
           ("Paiements à des tiers", "Tout paiement à un tiers autre que le cocontractant est interdit sauf accord écrit de la direction financière.", None),
       ]),
    _p("Algeria Disputes and Governing Law", "Risk Management",
       "Governing law and dispute resolution the company accepts.", [
           ("Droit applicable", "Les contrats sont soumis au droit algérien, sauf accord écrit de la direction juridique pour un contrat international.", None),
           ("Règlement amiable", "Tout litige fait d'abord l'objet d'une tentative de règlement amiable d'au moins 30 jours.", {"min_days": 30}),
           ("Juridiction ou arbitrage", "À défaut d'accord amiable, le litige est porté devant les juridictions algériennes compétentes ; l'arbitrage international n'est accepté que pour les contrats internationaux.", None),
       ]),
    _p("Algeria Intellectual Property", "Intellectual Property",
       "Ownership of work products and licences.", [
           ("Propriété des livrables", "Les livrables créés spécifiquement pour la société lui appartiennent dès leur paiement, y compris les droits patrimoniaux d'auteur.", None),
           ("Garantie d'éviction", "Le prestataire garantit la société contre toute action d'un tiers pour contrefaçon liée aux livrables.", None),
           ("Licences logicielles", "Toute licence logicielle précise sa durée, son périmètre et le nombre d'utilisateurs ; aucune licence ne peut être révoquée sans préavis de 90 jours.", {"min_notice_days": 90}),
       ]),
    _p("Algeria IT Services", "IT Security",
       "Requirements for IT, cloud and software service contracts.", [
           ("Hébergement des données", "Les données de la société sont hébergées en Algérie sauf accord écrit de la direction des systèmes d'information.", None),
           ("Niveau de service", "Le contrat fixe un niveau de service (SLA) d'au moins 99,5 % de disponibilité mensuelle, avec pénalités en cas de manquement.", {"min_availability_percent": 99.5}),
           ("Réversibilité", "En fin de contrat, le prestataire restitue les données dans un format exploitable dans un délai de 30 jours.", {"max_days": 30}),
       ]),
    _p("Algeria Insurance Requirements", "Insurance",
       "Insurance the company requires from its contractors.", [
           ("Responsabilité civile", "Le cocontractant justifie d'une assurance responsabilité civile professionnelle couvrant les dommages causés dans l'exécution du contrat.", None),
           ("Attestation", "Une attestation d'assurance en cours de validité est remise avant le début de l'exécution puis à chaque renouvellement.", None),
           ("Biens confiés", "Les biens de la société confiés au cocontractant sont assurés par celui-ci contre la perte, le vol et la destruction.", None),
       ]),
    _p("Algeria Termination Rules", "Risk Management",
       "How contracts may end.", [
           ("Préavis de résiliation", "Un contrat à durée indéterminée ne peut être résilié qu'avec un préavis écrit d'au moins 30 jours.", {"min_notice_days": 30}),
           ("Résiliation pour faute", "Tout manquement grave non corrigé dans les 15 jours d'une mise en demeure autorise la résiliation.", {"cure_days": 15}),
           ("Résiliation unilatérale", "Aucune clause ne peut permettre au cocontractant de résilier sans motif et sans préavis.", None),
           ("Tacite reconduction", "La tacite reconduction est limitée à une période d'un an renouvelable, résiliable avec préavis.", {"max_renewal_years": 1}),
       ]),
    _p("Algeria Tax Clauses", "Tax",
       "Tax-related terms in commercial contracts.", [
           ("Prix HT et TVA", "Les prix sont exprimés hors taxes, la TVA applicable étant indiquée séparément sur chaque facture.", None),
           ("Retenue à la source", "Pour les prestations de services fournies par des entreprises étrangères sans installation professionnelle en Algérie, le contrat précise qui supporte la retenue à la source.", None),
           ("Facturation", "Les factures comportent les mentions obligatoires (NIF, NIS, RC, article d'imposition) ; une facture incomplète n'est pas payée.", None),
       ]),
]
