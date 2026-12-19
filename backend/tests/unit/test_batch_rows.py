"""Batch creation: spreadsheet values made form values, CRM records mapped."""
from app.api.drafting import map_record, normalize_row
from app.services import contract_templates as ct


def _cdd():
    return ct.contract_templates()["cdd-chantier"]


def test_spreadsheet_dates_and_amounts_become_form_values():
    row = {"salarie_naissance": "02/03/1990", "date_debut": "4/1/2027", "salaire": "45 000", "essai_mois": "1",
           "amplitude": "8,5", "motif": "  pour le lot 3  ", "unknown_column": "x"}
    assert normalize_row(_cdd(), row) == {
        "salarie_naissance": "1990-03-02", "date_debut": "2027-01-04", "salaire": 45000, "essai_mois": 1,
        "amplitude": 8.5, "motif": "pour le lot 3",
    }


def test_empty_cells_fall_back_to_the_template_default_and_bad_values_pass_through():
    row = normalize_row(_cdd(), {"employeur": "", "salaire": "beaucoup", "date_fin": ""})
    assert row == {"salaire": "beaucoup"}
    errors = {e.key for e in ct.validate_values(_cdd(), row)}
    assert "salaire" in errors and "employeur" not in errors  # default "Batimed SPA" applies


def test_crm_record_mapping_fills_patterns_and_skips_empty_ones():
    props = {"firstname": "Hamza", "lastname": "Belaid", "address": "", "city": "", "dirham_fin_prevue": "",
             "amount": 19800000}
    mapping = {"salarie": "{firstname} {lastname}", "salarie_adresse": "{address}, {city}",
               "date_fin": "dirham_fin_prevue", "montant": "amount"}
    assert map_record(props, mapping) == {"salarie": "Hamza Belaid", "montant": 19800000}
