"""FR-REV-01: which file belongs to which contract version, and which files
a new version may be. Pure logic, no storage."""
from app.models.contract_version import ContractVersion
from app.services.versioning import MAX_CONTRACT_FILE_BYTES, contract_file_error, file_for_version


def _upload(version, file_id, previous):
    return ContractVersion.model_construct(
        contract_id="c", version=version, content_hash="h", author_id="u",
        source="upload", file_id=file_id, previous_file_id=previous,
    )


def test_contract_never_reuploaded_keeps_its_first_file():
    assert file_for_version(1, 3, "f1", []) == "f1"


def test_versions_before_the_first_upload_get_the_replaced_file():
    uploads = [_upload(4, "f2", "f1")]
    assert file_for_version(1, 5, "f2", uploads) == "f1"
    assert file_for_version(3, 5, "f2", uploads) == "f1"


def test_each_version_gets_the_latest_upload_at_or_before_it():
    uploads = [_upload(6, "f3", "f2"), _upload(3, "f2", "f1")]
    assert file_for_version(3, 7, "f3", uploads) == "f2"
    assert file_for_version(5, 7, "f3", uploads) == "f2"
    assert file_for_version(7, 7, "f3", uploads) == "f3"


def test_pasted_text_version_has_no_file():
    uploads = [_upload(2, None, "f1")]
    assert file_for_version(2, 2, None, uploads) is None
    assert file_for_version(1, 2, None, uploads) == "f1"


def test_version_out_of_range_has_no_file():
    assert file_for_version(0, 2, "f1", []) is None
    assert file_for_version(3, 2, "f1", []) is None


def test_non_upload_records_are_ignored():
    edit = ContractVersion.model_construct(contract_id="c", version=2, content_hash="h", author_id="u", source=None)
    assert file_for_version(2, 2, "f1", [edit]) == "f1"


def test_contract_file_types_and_size():
    assert contract_file_error("v2.pdf", 10) is None
    assert contract_file_error("SCAN.HEIC", None) is None
    assert contract_file_error("v2.exe", 10) is not None
    assert contract_file_error("noext", 10) is not None
    assert contract_file_error("v2.docx", MAX_CONTRACT_FILE_BYTES + 1) is not None


def test_placeholder_file_ids_are_not_files():
    # A contract drafted from a template, then given a real PDF at v6: the
    # versions before it had no file, only the template marker.
    uploads = [_upload(6, "f1", "template:cdd-chantier")]
    assert file_for_version(2, 6, "f1", uploads) is None
    assert file_for_version(6, 6, "f1", uploads) == "f1"
    assert file_for_version(1, 1, "template:nda", []) is None
    assert file_for_version(1, 1, "demo-seed", []) is None
