from typing import List, Optional
from datetime import datetime
from beanie import PydanticObjectId
from app.models.documentUploaded import ContractDocument, ContractStatus, StageStatus
from app.exceptions import ClauseNotFound, ContractSigned, ContractVersionConflict


class ContractRepository:

    @staticmethod
    async def create_contract(file_name: str, file_id: str, content: Optional[str] = None) -> ContractDocument:
        contract = ContractDocument(
            file_name=file_name,
            file_id=file_id,
            content=content,
            status=ContractStatus.DRAFT
        )
        await contract.insert()
        return contract

    @staticmethod
    async def get_contract_by_id(contract_id: PydanticObjectId) -> Optional[ContractDocument]:
        return await ContractDocument.get(contract_id)

    @staticmethod
    async def list_contracts(
        status: Optional[ContractStatus] = None,
        skip: int = 0,
        limit: int = 20,
        sort_by: Optional[str] = None,
        sort_order: Optional[str] = "desc",
        org_ids: Optional[List[str]] = None,
        user_id: Optional[str] = None,
    ) -> List[ContractDocument]:
        # NFR-02/FR-PIPE-10: scope to the caller's orgs, plus any org-less
        # contract they created (require_contract_role's "creator only"
        # fallback for contracts with no org_id — see app/deps/roles.py).
        query = {"$or": [{"org_id": {"$in": org_ids or []}}, {"org_id": None, "created_by": user_id}]}
        if status:
            query["status"] = status

        # Build the query
        find_query = ContractDocument.find(query)
        
        # Apply sorting if sort_by is provided
        if sort_by:
            # Map frontend sort field names to database field names
            sort_field = sort_by if sort_by in ["created_at", "last_updated", "file_name", "status"] else "created_at"
            sort_direction = -1 if sort_order == "desc" else 1
            find_query = find_query.sort((sort_field, sort_direction))
        else:
            # Default sort by created_at descending
            find_query = find_query.sort(("created_at", -1))
        
        return await find_query.skip(skip).limit(limit).to_list()

    @staticmethod
    async def update_contract_status(
        contract_id: PydanticObjectId,
        new_status: ContractStatus,
        expected_version: Optional[int] = None,
    ) -> Optional[ContractDocument]:
        contract = await ContractDocument.get(contract_id)
        if not contract:
            return None
        if expected_version is not None and contract.version != expected_version:
            raise ContractVersionConflict(
                extra_details={"current_version": contract.version}
            )
        contract.status = new_status
        contract.version += 1  # Auto-increment version on every update
        contract.last_updated = datetime.utcnow()
        await contract.save()
        return contract

    @staticmethod
    async def update_contract(
        contract_id: PydanticObjectId,
        content: Optional[str] = None,
        name: Optional[str] = None,
        category: Optional[str] = None,
        expected_version: Optional[int] = None,
    ) -> Optional[ContractDocument]:
        contract = await ContractDocument.get(contract_id)
        if not contract:
            return None

        # Optimistic concurrency: the caller loaded the contract at a
        # specific version and must prove it's still current before its
        # write is accepted — otherwise it would silently clobber whatever
        # someone else saved in between. Skipped when the caller doesn't
        # send a version (e.g. older/other callers of this method), rather
        # than treating "no version" as itself a conflict.
        if expected_version is not None and contract.version != expected_version:
            # #81: carries the actual current content (not just the version
            # number) so the frontend can offer a real Keep mine/Keep theirs
            # choice instead of a bare "reload and lose your draft" banner.
            raise ContractVersionConflict(
                extra_details={
                    "current_version": contract.version,
                    "current_content": contract.content,
                    "current_name": contract.file_name,
                    "current_category": contract.category,
                }
            )

        # FR-COMP-06: a raw content edit can change what clauses even exist,
        # so both stages go stale — unlike a single clause save (see
        # update_clause below), which only invalidates compliance.
        if content is not None and content != contract.content:
            contract.extraction.status = StageStatus.STALE
            contract.compliance.status = StageStatus.STALE
            _mark_facts_stale(contract)

        # Update fields if provided
        if content is not None:
            contract.content = content
        if name is not None:
            contract.file_name = name
        if category is not None:
            contract.category = category

        contract.version += 1
        contract.last_updated = datetime.utcnow()
        await contract.save()
        return contract

    @staticmethod
    async def upload_new_version(
        contract_id: PydanticObjectId,
        file_id: str,
        content: Optional[str],
        expected_version: Optional[int] = None,
    ) -> Optional[ContractDocument]:
        """FR-REV-01: the counterparty's next version replaces the content of
        the same contract. A file upload clears `content` so the extraction
        job reads the new file; pasted text is the content itself. Both
        stages go stale, as for a content edit (FR-COMP-06), and an earlier
        decision no longer applies: the contract is back under review
        (FR-REV-08). The previous file stays in storage, recorded on the
        version entry by the caller."""
        contract = await ContractDocument.get(contract_id)
        if not contract:
            return None
        if contract.status == ContractStatus.SIGNED:
            raise ContractSigned()
        if expected_version is not None and contract.version != expected_version:
            raise ContractVersionConflict(extra_details={"current_version": contract.version})

        contract.file_id = file_id
        contract.content = content
        contract.extraction.status = StageStatus.STALE
        contract.compliance.status = StageStatus.STALE
        _mark_facts_stale(contract)
        if contract.status in (ContractStatus.APPROVED, ContractStatus.REJECTED):
            contract.status = ContractStatus.UNDER_REVIEW
        contract.version += 1
        contract.last_updated = datetime.utcnow()
        await contract.save()
        return contract

    @staticmethod
    async def update_clause(
        contract_id: PydanticObjectId,
        clause_id: str,
        text: str,
        heading: Optional[str] = None,
        expected_version: Optional[int] = None,
    ) -> ContractDocument:
        """FR-AI-07/FR-COMP-06: persists one clause's text (from a
        confirmed regeneration or a manual fix), bumps the contract
        version, and marks compliance stale — the clause list itself is
        still valid, only whether it still passes compliance is now
        unknown, so extraction is left alone (unlike a full content edit)."""
        contract = await ContractDocument.get(contract_id)
        if not contract:
            raise ClauseNotFound("Contract not found")

        if expected_version is not None and contract.version != expected_version:
            raise ContractVersionConflict(
                extra_details={"current_version": contract.version}
            )

        target = next((c for c in (contract.clauses or []) if c.clause_id == clause_id), None)
        if target is None:
            raise ClauseNotFound(f"Clause '{clause_id}' not found on this contract")

        target.text = text
        if heading is not None:
            target.heading = heading

        contract.compliance.status = StageStatus.STALE
        _mark_facts_stale(contract)
        contract.version += 1
        # The findings on this clause were addressed by this edit, pending a
        # re-check. Kept (not deleted) so the next check is the judge; the
        # portfolio view stops counting them as open (services/projects.py).
        for finding in contract.risks or []:
            if any(a.get("clause_id") == clause_id for a in finding.get("affected_clauses") or []):
                finding.setdefault("addressed_in_version", contract.version)
        contract.last_updated = datetime.utcnow()
        await contract.save()
        return contract

    @staticmethod
    async def delete_contract(contract_id: PydanticObjectId) -> bool:
        contract = await ContractDocument.get(contract_id)
        if not contract:
            return False
        await contract.delete()
        return True


def _mark_facts_stale(contract) -> None:
    """Facts were read from text that just changed (FR-COMP-06)."""
    if contract.facts:
        contract.facts = {**contract.facts, "stale": True}
    # Jurisdictions were read from the same text (FR-COMP-09).
    if contract.jurisdictions:
        contract.jurisdictions = {**contract.jurisdictions, "stale": True}
    # The routing plan was made from the same clauses (FR-FIELD-02).
    if contract.routing_plan:
        contract.routing_plan = {**contract.routing_plan, "stale": True}
    # And each law domain's analysis of them (FR-FIELD-05).
    if contract.law_domains:
        contract.law_domains = {slug: {**rec, "stale": True} for slug, rec in contract.law_domains.items()}
    if contract.law_report:
        contract.law_report = {**contract.law_report, "stale": True}
