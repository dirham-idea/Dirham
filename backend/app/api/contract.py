
import asyncio
import base64
import hashlib
import re
from typing import Generator, List, Optional
import uuid
from beanie import PydanticObjectId
from fastapi import APIRouter, Body, Depends, File, HTTPException, Query, Request, Response, UploadFile
from fastapi.responses import HTMLResponse, StreamingResponse
from app import exceptions
from app.services.policy_access import visible_policy_owners
from app.minio import DocumentBucket
from app.models.documentUploaded import ContractDocument, ContractStatus, Signature, StageStatus
from app.models.policy import IndexStatus, PoStatus, Template
from app.repositories.contract import ContractRepository
from app.models.job import JobType, ProcessingJob
from app.services.approvals import supersede_earlier
from app.services.jetstream import publish_job
from app.services.jobs import get_active_job_for_contract, job_payload
from app.services.law_graph import LawGraph
from app.services.law_retrieval import contract_law_slice
from app.deps.deps import get_current_user
from app.deps.roles import require_contract_role
from app.models.organization import Membership, Role, role_at_least
from app.models.user import User
from app.services.organizations import get_or_create_personal_org, get_user_role_in_org
from app.services import contract_templates
from app.services.activity import log_activity
from app.services.notifications import create_notification
from app.models.notification import NotificationType
from app.services.clause_regeneration import regenerate_clause, regeneration_policy_context
from app.services.pdf_export import generate_contract_pdf
from app.services.http_headers import content_disposition, export_filename
from app.models.contract_analysis import ContractAnalysis
from app.models.contract_version import ContractVersion
from app.models.review_round import ReviewRound
from app.services.versioning import (
    stored_file_id,
    clauses_snapshot,
    contract_file_error,
    file_for_version,
    get_contract_versions,
    record_contract_version,
)
from app.services.integrations import hubspot
from app.services.integrations.webhook import deliver_event


router = APIRouter(prefix="/contract", tags=["Contract"])

# FR-PIPE-09: `approved`, `rejected` and `signed` only ever come from a
# human via this endpoint (or the approval workflow, out of scope here) —
# never from a pipeline job completing. This also blocks nonsensical jumps
# like draft -> signed.
_ALLOWED_STATUS_TRANSITIONS: dict[ContractStatus, set[ContractStatus]] = {
    ContractStatus.DRAFT: {ContractStatus.UNDER_REVIEW},
    ContractStatus.UNDER_REVIEW: {ContractStatus.APPROVED, ContractStatus.REJECTED},
    ContractStatus.APPROVED: {ContractStatus.SIGNED},
    ContractStatus.REJECTED: {ContractStatus.UNDER_REVIEW},
    ContractStatus.PROCESSING_FAILED: set(),
    ContractStatus.SIGNED: set(),
}

_DATA_URL_RE = re.compile(r"^data:(image/\w+);base64,(.+)$", re.DOTALL)


def _decode_signature_image(data_url: str) -> tuple[bytes, str]:
    """FR-SIGN-01: the signature always arrives as a rasterized PNG data
    URL — drawn on a canvas or typed and rendered to one client-side —
    so the backend only ever needs to handle one shape, whichever way it
    was captured."""
    match = _DATA_URL_RE.match(data_url)
    if not match:
        raise HTTPException(status_code=400, detail="signature_image must be a base64 image data URL")
    content_type, encoded = match.groups()
    try:
        return base64.b64decode(encoded), content_type
    except Exception:
        raise HTTPException(status_code=400, detail="signature_image is not valid base64")
@router.get("/upload-page", response_class=HTMLResponse)
async def get_signed_url():
    file_id = str(uuid.uuid4())
    file_name = f"contract_{file_id}.pdf"

    doc_bucket = DocumentBucket(file_prefix="contracts")
    signed_url = await doc_bucket.get_presigned_put_url(
        object_name=file_name,
        expires_in_seconds=20
    )

    contract_doc = ContractDocument(
        file_name=file_name,
        file_id=file_id,
    )
    await contract_doc.insert()

    html = f"""
    <html>
        <head>
            <title>Upload Contract</title>
            <style>
                body {{
                    font-family: Arial, sans-serif;
                    background-color: #f8f9fa;
                    display: flex;
                    justify-content: center;
                    align-items: center;
                    height: 100vh;
                    margin: 0;
                }}
                .container {{
                    background: white;
                    padding: 2rem 3rem;
                    border-radius: 12px;
                    box-shadow: 0 4px 12px rgba(0, 0, 0, 0.1);
                    text-align: center;
                    width: 400px;
                }}
                h3 {{
                    margin-bottom: 1rem;
                    color: #333;
                }}
                form {{
                    display: flex;
                    flex-direction: column;
                    gap: 1rem;
                }}
                input[type="file"] {{
                    border: 1px solid #ccc;
                    padding: 0.5rem;
                    border-radius: 6px;
                }}
                input[type="submit"] {{
                    background-color: #007bff;
                    color: white;
                    border: none;
                    padding: 0.75rem;
                    border-radius: 6px;
                    cursor: pointer;
                    font-size: 1rem;
                }}
                input[type="submit"]:hover {{
                    background-color: #0056b3;
                }}
                p {{
                    color: #666;
                    font-size: 0.9rem;
                    margin-top: 1rem;
                }}
                .info {{
                    background-color: #e9ecef;
                    padding: 0.5rem;
                    border-radius: 8px;
                    margin-top: 1rem;
                }}
            </style>
        </head>
        <body>
            <div class="container">
                <h3>Upload Your Contract</h3>
                <form action="{signed_url}" method="put" enctype="multipart/form-data">
                    <input type="file" name="file" accept=".pdf,.docx,.txt" required />
                    <input type="submit" value="Upload" />
                </form>
                <div class="info">
                    <p>Contract ID: {contract_doc.id}</p>
                    <p>File ID: {file_id}</p>
                    <p><strong>⚠️ URL expires in 20 minutes.</strong></p>
                </div>
            </div>
        </body>
    </html>
    """
    return HTMLResponse(content=html)

@router.post("/upload-contract", description="Upload contract image, PDF, text, or handwriting", response_model=ContractDocument)
async def upload_contract(
    request: Request,
    user: User = Depends(get_current_user),
):
    """
    Upload a contract either as a file or as text content.
    - For file uploads: send as multipart/form-data with 'file', 'name', and 'category' fields
    - For text content: send as multipart/form-data with 'content', 'name', and 'category' fields
    """
    org = await get_or_create_personal_org(str(user.id), user.full_name)
    doc_bucket = DocumentBucket(file_prefix="contracts")

    # Get form data to extract all fields
    form_data = await request.form()
    file = form_data.get("file")
    name = form_data.get("name")
    category = form_data.get("category")
    content = form_data.get("content")

    file_id = str(uuid.uuid4())
    extracted_data = None
    final_file_name = None

    if file and hasattr(file, 'filename'):
        # Handle file upload (multipart/form-data). Key the stored object by
        # the generated uuid, NOT the raw upload filename — two uploads named
        # "contract.pdf" would otherwise overwrite each other in MinIO and the
        # older contract's "Original Document" view would silently show the
        # newer file. The human filename is preserved in file_name + the
        # object's metadata.
        file_id = await doc_bucket.put(file=file, object_name=file_id)
        final_file_name = name if name else file.filename
        # Text extraction (OCR/parsing) is deferred to the extraction job
        # (FR-PIPE-02, FR-EXT-05/D-3) instead of running here: it used to
        # block this request for the full OCR round-trip, and a failure
        # string from it was saved straight into `content` as if it were the
        # real contract text. `content` stays None until that job runs.
    elif content:
        # Handle text content upload
        final_file_name = name if name else f"draft_contract_{file_id}.txt"
        extracted_data = content
    else:
        raise HTTPException(status_code=400, detail="Either a file or content must be provided.")
    
    contract_doc = ContractDocument(
        file_name=final_file_name,
        file_id=file_id,
        category=category,
        content=extracted_data,
        org_id=str(org.id),
        created_by=str(user.id),
    )
    print(f"Creating contract: name={contract_doc.file_name}, category={category}")
    await contract_doc.insert()

    await log_activity(
        org_id=str(org.id),
        actor_id=str(user.id),
        action_type="contract.created",
        target_type="contract",
        target_id=str(contract_doc.id),
        metadata={"file_name": contract_doc.file_name},
    )

    # Return the document - FastAPI will serialize it properly with response_model
    return contract_doc


@router.post("/{contract_id}/extract-clauses", status_code=202)
async def extract_clauses_endpoint(
    contract_id: PydanticObjectId,
    _contract: ContractDocument = Depends(require_contract_role(Role.EDITOR)),
):
    """
    Enqueues clause extraction as a durable background job instead of
    blocking the request for the full LLM call. Returns immediately with a
    job_id — poll/stream GET /jobs/{job_id}(/stream) for progress and the
    final result.
    """
    if await get_active_job_for_contract(str(contract_id)):
        raise HTTPException(status_code=409, detail="A job is already running for this contract")

    job = ProcessingJob(contract_id=str(contract_id), job_type=JobType.EXTRACT_CLAUSES)
    await job.insert()
    await publish_job(JobType.EXTRACT_CLAUSES.value, str(job.id), str(contract_id))

    return {"job_id": str(job.id)}


@router.post("/{contract_id}/compliance-check", status_code=202)
async def compliance_check_endpoint(
    contract_id: PydanticObjectId,
    policy_ids: Optional[List[str]] = Body(default=None, embed=True),
    user: User = Depends(get_current_user),
    contract: ContractDocument = Depends(require_contract_role(Role.EDITOR)),
):
    """
    Enqueues the compliance check as a durable background job. See
    extract_clauses_endpoint's docstring — same enqueue-and-return-job_id
    pattern.
    """
    if await get_active_job_for_contract(str(contract_id)):
        raise HTTPException(status_code=409, detail="A job is already running for this contract")

    if not contract.clauses or len(contract.clauses) == 0:
        raise HTTPException(
            status_code=400,
            detail="No clauses found. Run extraction first."
        )

    if policy_ids:
        # Reject malformed ids here rather than letting a bad one reach
        # PydanticObjectId(...) deep in the worker (crashes the job), and
        # require the policy to be in the caller's shared library (theirs,
        # a teammate's or a starter one) so a caller can't point the check
        # at a stranger's entry to inject arbitrary clause content.
        if not all(PydanticObjectId.is_valid(pid) for pid in policy_ids):
            raise HTTPException(status_code=400, detail="One or more policy_ids are malformed.")
        owned = await Template.find({
            "_id": {"$in": [PydanticObjectId(pid) for pid in policy_ids]},
            "created_by": {"$in": await visible_policy_owners(user)},
            "status": {"$ne": PoStatus.DELETED},
        }).to_list()
        if len(owned) != len(set(policy_ids)):
            raise HTTPException(
                status_code=400,
                detail="One or more policy_ids do not exist in your library.",
            )
        # Only reviewed, searchable policies can ground a check (#46): a
        # draft (e.g. drafted by web discovery) must be activated first, and
        # a policy whose clauses never reached the index would match nothing.
        for policy in owned:
            if policy.status != PoStatus.ACTIVE:
                raise HTTPException(
                    status_code=400,
                    detail=f'Policy "{policy.name}" is {policy.status.value}: activate it before using it in a compliance check.',
                )
            if policy.index_status == IndexStatus.FAILED:
                raise HTTPException(
                    status_code=400,
                    detail=f'Policy "{policy.name}" could not be indexed when it was saved: save it again, then retry.',
                )

    job = ProcessingJob(
        contract_id=str(contract_id),
        job_type=JobType.COMPLIANCE_CHECK,
        policy_ids=policy_ids,
    )
    await job.insert()
    await publish_job(JobType.COMPLIANCE_CHECK.value, str(job.id), str(contract_id))

    return {"job_id": str(job.id)}


@router.post("/{contract_id}/retry", status_code=202)
async def retry_processing_endpoint(
    contract_id: PydanticObjectId,
    domain: Optional[str] = None,
    contract: ContractDocument = Depends(require_contract_role(Role.EDITOR)),
):
    """
    Re-enqueues whichever stage crashed for a contract stuck in
    PROCESSING_FAILED (see run_extract_clauses_job/run_compliance_check_job's
    except branches) — extraction if it never produced clauses, compliance
    check otherwise. Lets the UI offer a plain "Retry" action instead of the
    contract being stuck looking permanently rejected.
    """
    if await get_active_job_for_contract(str(contract_id)):
        raise HTTPException(status_code=409, detail="A job is already running for this contract")

    # FR-FIELD-05: ?domain=labor re-runs that law domain only.
    if domain is not None:
        if contract.compliance.status != StageStatus.DONE or domain not in (contract.law_domains or {}):
            raise HTTPException(status_code=404, detail=f"No law domain {domain!r} in this contract's last check")
        job = ProcessingJob(contract_id=str(contract_id), job_type=JobType.LAW_DOMAIN, params={"domain": domain})
        await job.insert()
        await publish_job(JobType.LAW_DOMAIN.value, str(job.id), str(contract_id))
        return {"job_id": str(job.id)}

    # Extraction reruns whenever it never finished, not only when there are
    # no clauses: after a new version (FR-REV-01) the old version's clauses
    # are still there, and compliance must never run on them.
    if not contract.clauses or contract.extraction.status != StageStatus.DONE:
        job = ProcessingJob(contract_id=str(contract_id), job_type=JobType.EXTRACT_CLAUSES)
        await job.insert()
        await publish_job(JobType.EXTRACT_CLAUSES.value, str(job.id), str(contract_id))
    else:
        job = ProcessingJob(contract_id=str(contract_id), job_type=JobType.COMPLIANCE_CHECK)
        await job.insert()
        await publish_job(JobType.COMPLIANCE_CHECK.value, str(job.id), str(contract_id))

    return {"job_id": str(job.id)}


@router.post("/{contract_id}/law-report/summary", status_code=202)
async def retry_law_summary(
    contract_id: PydanticObjectId,
    contract: ContractDocument = Depends(require_contract_role(Role.EDITOR)),
):
    """FR-FIELD-06: writes the law report's summary again, as a job."""
    if await get_active_job_for_contract(str(contract_id)):
        raise HTTPException(status_code=409, detail="A job is already running for this contract")
    report = contract.law_report or {}
    if not report or report.get("stale"):
        raise HTTPException(status_code=404, detail="No current law report to summarize")
    job = ProcessingJob(contract_id=str(contract_id), job_type=JobType.LAW_SUMMARY)
    await job.insert()
    await publish_job(JobType.LAW_SUMMARY.value, str(job.id), str(contract_id))
    return {"job_id": str(job.id)}


# HEAD too: the overview probes for the file before showing it, and a
# GET-only route answered 405, so the original document never appeared.
@router.api_route("/{contract_id}/file", methods=["GET", "HEAD"])
async def get_contract_file(
    contract_id: PydanticObjectId,
    contract: ContractDocument = Depends(require_contract_role(Role.VIEWER)),
):
    """
    Streams back the original uploaded/scanned file (not the OCR'd text) so
    the UI can show the real document instead of just the extracted
    content. Hand-written contracts never had a real file put into MinIO
    (upload_contract only stores one for the file-upload branch), so this
    404s for those — the frontend should treat that as "no source file",
    not an error.
    """
    file_id = stored_file_id(contract.file_id)
    if not file_id:
        raise HTTPException(status_code=404, detail="No file attached to this contract")

    doc_bucket = DocumentBucket(file_prefix="contracts")
    try:
        data, filename, content_type = await doc_bucket.get(file_id)
    except exceptions.NotFound:
        raise HTTPException(status_code=404, detail="File not found in storage")

    return Response(
        content=data,
        media_type=content_type,
        headers={"Content-Disposition": content_disposition("inline", filename)},
    )


@router.get("/{contract_id}/export.pdf")
async def export_contract_pdf(
    contract_id: PydanticObjectId,
    contract: ContractDocument = Depends(require_contract_role(Role.VIEWER)),
):
    """FR-SIGN-02: a real, paginated PDF of the contract's own content —
    available at any status; only a `signed` contract's PDF includes the
    signature block, since that's the only status with one to show."""
    pdf_bytes = await generate_contract_pdf(contract)
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": content_disposition("attachment", export_filename(contract.file_name))},
    )


@router.get("/{contract_id}/treatment-status")
async def get_treatment_status(
    contract: ContractDocument = Depends(require_contract_role(Role.VIEWER)),
):
    """
    FR-PIPE-06: one consolidated treatment state, so the UI never has to
    infer "treated" from null clauses/risks. `next_action` names the single
    pipeline action that would move the contract forward, or None once
    both stages are done — or while a job is queued/running, since starting
    another one would only 409. `active_job` carries that job's progress so
    a queued job (stage still `pending`) reads as "treating", not "not
    treated".
    """
    extraction = contract.extraction
    compliance = contract.compliance
    active_job = await get_active_job_for_contract(str(contract.id))

    if active_job:
        next_action = None
    elif extraction.status == StageStatus.FAILED:
        next_action = "retry_extraction"
    elif compliance.status == StageStatus.FAILED:
        next_action = "retry_compliance"
    elif extraction.status != StageStatus.DONE:
        next_action = "extract_clauses"
    elif compliance.status != StageStatus.DONE:
        next_action = "compliance_check"
    else:
        next_action = None

    # FR-FIELD-05: one status per law domain of the last check.
    law_domains = {
        slug: "stale" if rec.get("stale") else rec.get("status", "pending")
        for slug, rec in (contract.law_domains or {}).items()
    }
    if active_job and active_job.job_type == JobType.LAW_DOMAIN:
        law_domains[(active_job.params or {}).get("domain", "")] = "running"
    elif active_job and active_job.job_type == JobType.COMPLIANCE_CHECK:
        law_domains = {slug: "running" for slug in law_domains}

    return {
        "extraction": extraction.model_dump(mode="json"),
        "compliance": compliance.model_dump(mode="json"),
        "law_domains": law_domains,
        "treated": extraction.status == StageStatus.DONE and compliance.status == StageStatus.DONE,
        "next_action": next_action,
        "active_job": job_payload(active_job) if active_job else None,
    }


@router.get("/{contract_id}")
async def get_contract(
    contract_id: PydanticObjectId,
    contract: ContractDocument = Depends(require_contract_role(Role.VIEWER)),
):
    """
    Retrieve a contract by its ID. If clause extraction or the compliance
    check is still running for this contract, `active_job` carries that
    job's live status — the frontend uses it to render a processing/status
    screen instead of details that don't fully exist yet, without a
    separate request to figure out whether anything is in flight.
    """
    active_job = await get_active_job_for_contract(str(contract_id))

    # by_alias=True so this matches every other contract endpoint's shape
    # (they go through response_model=ContractDocument, which serializes the
    # id field as "_id" — a bare model_dump() here returned "id" instead,
    # leaving contract._id undefined on the frontend detail page).
    payload = contract.model_dump(mode="json", by_alias=True)
    payload["active_job"] = job_payload(active_job) if active_job else None
    return payload



@router.get("/{contract_id}/law")
async def get_contract_law(
    contract_id: PydanticObjectId,
    contract: ContractDocument = Depends(require_contract_role(Role.VIEWER)),
):
    """The law the last compliance check used (FR-LAW-08): its articles with
    the clauses they were retrieved for, the REFERS_TO/AMENDED_BY edges
    between them and the findings citing them. 502 when the law graph is
    down, rather than an empty slice."""
    return await contract_law_slice(contract.law_check, contract.risks, LawGraph.driver)


@router.get("/", response_model=list[ContractDocument])
async def list_contracts(
    status: Optional[ContractStatus] = Query(None),
    skip: int = Query(0),
    limit: int = Query(20),
    sort_by: Optional[str] = Query(None),
    sort_order: Optional[str] = Query("desc"),
    user: User = Depends(get_current_user),
):
    memberships = await Membership.find(Membership.user_id == str(user.id)).to_list()
    org_ids = [m.org_id for m in memberships]
    contracts = await ContractRepository.list_contracts(
        status, skip, limit, sort_by, sort_order, org_ids=org_ids, user_id=str(user.id)
    )
    return contracts

@router.put("/{contract_id}/status", response_model=ContractDocument)
async def update_contract_status(
    contract_id: PydanticObjectId,
    new_status: ContractStatus = Body(...),
    expected_version: Optional[int] = Body(None),
    signature_image: Optional[str] = Body(None),
    user: User = Depends(get_current_user),
    contract: ContractDocument = Depends(require_contract_role(Role.EDITOR)),
):
    if new_status not in _ALLOWED_STATUS_TRANSITIONS.get(contract.status, set()):
        raise HTTPException(
            status_code=400,
            detail=f"Cannot move a contract from {contract.status.value} to {new_status.value}",
        )

    if new_status == ContractStatus.APPROVED:
        org_id = getattr(contract, "org_id", None)
        if org_id:
            role = await get_user_role_in_org(str(user.id), org_id)
            if not role or not role_at_least(role, Role.ADMIN):
                raise HTTPException(status_code=403, detail="Approving a contract requires the Admin role")

    signature: Optional[Signature] = None
    if new_status == ContractStatus.SIGNED:
        # FR-SIGN-01: signing requires a real captured signature, never a
        # bare status flip — the signer's identity comes from the session,
        # never the request body.
        if not signature_image:
            raise HTTPException(status_code=400, detail="A signature is required to sign a contract")
        image_bytes, content_type = _decode_signature_image(signature_image)
        signature_bucket = DocumentBucket(file_prefix="signatures")
        image_key = await signature_bucket.put_bytes(
            image_bytes, content_type, filename=f"{contract_id}-signature.png"
        )
        signature = Signature(image_key=image_key, signer_id=str(user.id), signer_name=user.full_name)

    updated = await ContractRepository.update_contract_status(
        contract_id, new_status, expected_version
    )
    if not updated:
        raise HTTPException(status_code=404, detail="Contract not found")

    if signature:
        await updated.update({"$set": {"signature": signature.model_dump(mode="json")}})
        updated.signature = signature

    org_id = getattr(updated, "org_id", None)
    if org_id:
        await log_activity(
            org_id=org_id,
            actor_id=str(user.id),
            action_type="contract.status_changed",
            target_type="contract",
            target_id=str(contract_id),
            metadata={"new_status": new_status.value},
        )
        if signature:
            await log_activity(
                org_id=org_id,
                actor_id=str(user.id),
                action_type="contract.signed",
                target_type="contract",
                target_id=str(contract_id),
                metadata={"signer_name": signature.signer_name},
            )

        # FR-INT-01: only a human moving a contract to approved counts as
        # the "contract.approved" integration event — never a pipeline job
        # (mirrors the same human-only rule the status transitions
        # themselves already enforce, see _ALLOWED_STATUS_TRANSITIONS).
        if new_status == ContractStatus.APPROVED:
            await deliver_event(
                org_id,
                "contract.approved",
                {
                    "contract_id": str(contract_id),
                    "file_name": updated.file_name,
                    "compliance_score": updated.compliance_score,
                },
            )

    creator_id = getattr(updated, "created_by", None)
    if creator_id and creator_id != str(user.id):
        await create_notification(
            user_id=creator_id,
            type=NotificationType.CONTRACT_STATUS_CHANGED,
            body=f'"{updated.file_name}" status changed to {new_status.value}',
            link=f"/contracts/{contract_id}",
        )
    return updated

@router.put("/{contract_id}", response_model=ContractDocument)
async def update_contract(
    contract_id: PydanticObjectId,
    content: Optional[str] = Body(None),
    name: Optional[str] = Body(None),
    category: Optional[str] = Body(None),
    expected_version: Optional[int] = Body(None),
    user: User = Depends(get_current_user),
    _contract: ContractDocument = Depends(require_contract_role(Role.EDITOR)),
):
    """Update contract content, name, and/or category"""
    changed_fields = [k for k, v in {"content": content, "name": name, "category": category}.items() if v is not None]

    updated = await ContractRepository.update_contract(
        contract_id, content, name, category, expected_version
    )
    if not updated:
        raise HTTPException(status_code=404, detail="Contract not found")

    # #47: a version snapshot for every save, regardless of org_id — unlike
    # the activity feed (org-scoped), a contract's own version history has
    # nowhere else to live even for the org-less "creator only" contracts
    # handled by require_contract_role.
    await record_contract_version(
        contract_id=str(contract_id),
        version=updated.version,
        author_id=str(user.id),
        old_content=_contract.content,
        new_content=updated.content,
        changed_fields=changed_fields,
    )

    org_id = getattr(updated, "org_id", None)
    if org_id:
        await log_activity(
            org_id=org_id,
            actor_id=str(user.id),
            action_type="contract.updated",
            target_type="contract",
            target_id=str(contract_id),
            # version links this entry to its ContractVersion snapshot
            # (#47) so the Activity tab can point at the real diff/hash
            # instead of just naming which fields changed.
            metadata={"fields": changed_fields, "version": updated.version},
        )
    return updated


def template_fix(contract: ContractDocument, clause_id: str) -> Optional[dict]:
    template_meta = getattr(contract, "template", None) or {}
    template = contract_templates.get_template(template_meta.get("template_id", ""))
    clause = next((c for c in (contract.clauses or []) if c.clause_id == clause_id), None)
    if not template or not clause:
        return None
    findings = [f for f in (contract.risks or [])
                if not f.get("addressed_in_version")
                and any(a.get("clause_id") == clause_id for a in f.get("affected_clauses") or [])]
    return contract_templates.propose_fix(template, template_meta.get("values") or {}, clause.heading or "", findings)


@router.post("/{contract_id}/clauses/{clause_id}/regenerate")
async def regenerate_clause_endpoint(
    contract_id: PydanticObjectId,
    clause_id: str,
    contract: ContractDocument = Depends(require_contract_role(Role.EDITOR)),
):
    """FR-AI-07: proposes a rewrite for one clause. Nothing is saved here —
    the caller confirms via PATCH /{contract_id}/clauses/{clause_id}."""
    if not any(c.clause_id == clause_id for c in (contract.clauses or [])):
        raise HTTPException(status_code=404, detail=f"Clause '{clause_id}' not found on this contract")

    # A contract drafted from a template is repaired by its template when the
    # findings on this clause are the template's own: instant and the same
    # every time, no model involved (#30).
    fix = template_fix(contract, clause_id)
    if fix:
        return fix

    # regenerate_clause is a blocking LLM call — off the event loop, same
    # pattern as /suggestions/generate.
    policy_context = await regeneration_policy_context(contract, clause_id)
    result = await asyncio.to_thread(regenerate_clause, contract, clause_id, policy_context)
    return result.model_dump()


@router.patch("/{contract_id}/clauses/{clause_id}", response_model=ContractDocument)
async def update_clause_endpoint(
    contract_id: PydanticObjectId,
    clause_id: str,
    text: str = Body(...),
    heading: Optional[str] = Body(None),
    expected_version: Optional[int] = Body(None),
    user: User = Depends(get_current_user),
    contract: ContractDocument = Depends(require_contract_role(Role.EDITOR)),
):
    """FR-AI-07: persists a confirmed clause rewrite (or a manual edit).
    Only runs on explicit confirm — see the frontend's diff dialog."""
    before = next((c for c in (contract.clauses or []) if c.clause_id == clause_id), None)

    updated = await ContractRepository.update_clause(
        contract_id, clause_id, text, heading, expected_version
    )

    # #47: a clause save (#26) is still a contract-content save, diffed on
    # just that clause's text rather than the whole document.
    await record_contract_version(
        contract_id=str(contract_id),
        version=updated.version,
        author_id=str(user.id),
        old_content=before.text if before else None,
        new_content=text,
        changed_fields=["clauses"],
        # FR-REV-02: a clause save leaves the clause list valid, so the
        # version it creates carries the clauses as saved.
        clauses_snapshot=clauses_snapshot(updated.clauses),
    )

    org_id = getattr(updated, "org_id", None)
    if org_id:
        await log_activity(
            org_id=org_id,
            actor_id=str(user.id),
            action_type="contract.clause_updated",
            target_type="contract",
            target_id=str(contract_id),
            metadata={
                "clause_id": clause_id,
                "before_hash": hashlib.sha256((before.text if before else "").encode()).hexdigest(),
                "after_hash": hashlib.sha256(text.encode()).hexdigest(),
                "version": updated.version,
            },
        )
    return updated


@router.get("/{contract_id}/versions")
async def list_contract_versions(
    contract_id: PydanticObjectId,
    skip: int = Query(0),
    limit: int = Query(50),
    _contract: ContractDocument = Depends(require_contract_role(Role.VIEWER)),
):
    """FR-AUD-02: real per-version records — content hash, author, diff
    summary — backed by ContractVersion, never generated client-side."""
    versions = await get_contract_versions(str(contract_id), skip=skip, limit=limit)
    uploads = await ContractVersion.find(
        ContractVersion.contract_id == str(contract_id), ContractVersion.source == "upload"
    ).to_list()
    return [
        {
            "id": str(v.id),
            "version": v.version,
            "content_hash": v.content_hash,
            "author_id": v.author_id,
            "diff_summary": v.diff_summary,
            "changed_fields": v.changed_fields,
            "created_at": v.created_at.isoformat(),
            "source": v.source,
            "file_name": v.file_name,
            "previous_file_name": v.previous_file_name,
            # Whether GET /versions/{n}/file has a file for this version
            # (FR-REV-01), so the UI only offers downloads that exist.
            "has_file": file_for_version(v.version, _contract.version, _contract.file_id, uploads) is not None,
        }
        for v in versions
    ]


@router.get("/{contract_id}/versions/{version}")
async def get_contract_version(
    contract_id: PydanticObjectId,
    version: int,
    contract: ContractDocument = Depends(require_contract_role(Role.VIEWER)),
):
    """FR-REV-02: one version's clause snapshot and the latest analysis run
    on it. A version recorded before snapshots existed, or a number bumped
    by a status change, loads with nulls rather than failing."""
    if version < 1 or version > contract.version:
        raise HTTPException(status_code=404, detail="No such version")
    record = await ContractVersion.find_one(
        ContractVersion.contract_id == str(contract_id), ContractVersion.version == version
    )
    analyses = ContractAnalysis.find(
        ContractAnalysis.contract_id == str(contract_id), ContractAnalysis.version == version
    )
    count = await analyses.count()
    latest = await analyses.sort("-checked_at").first_or_none()
    round_ = await ReviewRound.find(
        ReviewRound.contract_id == str(contract_id), ReviewRound.to_version == version
    ).sort("-computed_at", "-_id").first_or_none()
    return {
        "version": version,
        "record": (
            {
                "id": str(record.id),
                "content_hash": record.content_hash,
                "author_id": record.author_id,
                "source": record.source,
                "changed_fields": record.changed_fields,
                "created_at": record.created_at.isoformat(),
            }
            if record
            else None
        ),
        "clauses_snapshot": (
            [c.model_dump() for c in record.clauses_snapshot]
            if record and record.clauses_snapshot is not None
            else None
        ),
        "analysis": latest.model_dump(mode="json", exclude={"revision_id"}) if latest else None,
        "analyses_count": count,
        # FR-REV-03/04: the latest review round that ended at this version.
        "round": round_.model_dump(mode="json", exclude={"revision_id"}) if round_ else None,
    }


@router.post("/{contract_id}/versions", status_code=202)
async def upload_contract_version(
    contract_id: PydanticObjectId,
    request: Request,
    user: User = Depends(get_current_user),
    contract: ContractDocument = Depends(require_contract_role(Role.EDITOR)),
):
    """FR-REV-01: the counterparty's next version of the same contract, as
    a file or pasted text (multipart form: `file` or `content`, plus
    `expected_version`). The previous file is kept, the version is bumped,
    both stages go stale and extraction is queued as a job; the client then
    chains compliance as for any treatment (FR-PIPE-07)."""
    form = await request.form()
    file = form.get("file")
    content = form.get("content")
    raw_version = form.get("expected_version")
    try:
        expected_version = int(raw_version) if raw_version not in (None, "") else None
    except (TypeError, ValueError):
        raise HTTPException(status_code=400, detail="expected_version must be a number.")

    has_file = bool(file is not None and hasattr(file, "filename") and file.filename)
    text = content.strip() if isinstance(content, str) else ""
    if not has_file and not text:
        raise HTTPException(status_code=400, detail="Either a file or content must be provided.")
    if has_file:
        error = contract_file_error(file.filename, getattr(file, "size", None))
        if error:
            raise HTTPException(status_code=400, detail=error)

    # Every refusal happens before the file is stored, so a refused upload
    # leaves nothing behind in MinIO. The repository checks again on write.
    if contract.status == ContractStatus.SIGNED:
        raise exceptions.ContractSigned()
    if expected_version is not None and contract.version != expected_version:
        raise exceptions.ContractVersionConflict(extra_details={"current_version": contract.version})
    if await get_active_job_for_contract(str(contract_id)):
        raise HTTPException(status_code=409, detail="A job is already running for this contract")

    previous_file_id = contract.file_id
    previous_file_name = contract.file_name
    new_file_id = str(uuid.uuid4())
    new_file_name = None
    if has_file:
        new_file_id = await DocumentBucket(file_prefix="contracts").put(file=file, object_name=new_file_id)
        new_file_name = file.filename

    updated = await ContractRepository.upload_new_version(
        contract_id,
        file_id=new_file_id,
        content=None if has_file else text,
        expected_version=expected_version,
    )
    if not updated:
        raise HTTPException(status_code=404, detail="Contract not found")

    await record_contract_version(
        contract_id=str(contract_id),
        version=updated.version,
        author_id=str(user.id),
        old_content=contract.content,
        new_content=updated.content,
        changed_fields=["file"] if has_file else ["content"],
        source="upload",
        # Pasted text has no stored file; the uuid on the contract is only
        # a placeholder key, as for a first upload of text.
        file_id=new_file_id if has_file else None,
        file_name=new_file_name,
        previous_file_id=previous_file_id,
        previous_file_name=previous_file_name,
    )

    # FR-REV-07: an approval of an earlier version no longer applies.
    superseded = await supersede_earlier(str(contract_id), updated.version)

    job = ProcessingJob(contract_id=str(contract_id), job_type=JobType.EXTRACT_CLAUSES)
    await job.insert()
    await publish_job(JobType.EXTRACT_CLAUSES.value, str(job.id), str(contract_id))

    org_id = getattr(updated, "org_id", None)
    if org_id:
        metadata = {"version": updated.version}
        if new_file_name:
            metadata["file_name"] = new_file_name
        if superseded:
            metadata["approvals_superseded"] = len(superseded)
        await log_activity(
            org_id=org_id,
            actor_id=str(user.id),
            action_type="contract.version_uploaded",
            target_type="contract",
            target_id=str(contract_id),
            metadata=metadata,
        )

    return {"job_id": str(job.id), "version": updated.version, "approvals_superseded": len(superseded)}


@router.get("/{contract_id}/versions/{version}/file")
async def get_contract_version_file(
    contract_id: PydanticObjectId,
    version: int,
    contract: ContractDocument = Depends(require_contract_role(Role.VIEWER)),
):
    """FR-REV-01: the original file of an earlier version. 404 when that
    version had no file (pasted text) or is out of range."""
    uploads = await ContractVersion.find(
        ContractVersion.contract_id == str(contract_id), ContractVersion.source == "upload"
    ).to_list()
    file_id = file_for_version(version, contract.version, contract.file_id, uploads)
    if not file_id:
        raise HTTPException(status_code=404, detail="No file for this version")
    try:
        data, filename, content_type = await DocumentBucket(file_prefix="contracts").get(file_id)
    except exceptions.NotFound:
        raise HTTPException(status_code=404, detail="File not found in storage")
    return Response(
        content=data,
        media_type=content_type,
        headers={"Content-Disposition": content_disposition("attachment", filename)},
    )


@router.post("/{contract_id}/sync")
async def sync_contract_endpoint(
    contract_id: PydanticObjectId,
    contract: ContractDocument = Depends(require_contract_role(Role.EDITOR)),
):
    """FR-INT: manual "Sync now" — pushes this contract to whatever's
    connected (webhook + HubSpot), regardless of auto-sync events, so a
    user isn't stuck waiting for the next approval/compliance run to
    retry a delivery that failed earlier."""
    org_id = getattr(contract, "org_id", None)
    if not org_id:
        raise HTTPException(status_code=400, detail="This contract has no organization to sync from")

    payload = {
        "contract_id": str(contract_id),
        "file_name": contract.file_name,
        "status": contract.status.value,
        "compliance_score": contract.compliance_score,
    }
    await deliver_event(org_id, "contract.manual_sync", payload, force=True)
    await hubspot.push_contract(org_id, contract)
    return {"status": "synced"}


@router.delete("/{contract_id}", response_model=dict)
async def delete_contract(
    contract_id: PydanticObjectId,
    user: User = Depends(get_current_user),
    _contract: ContractDocument = Depends(require_contract_role(Role.ADMIN)),
):
    org_id = getattr(_contract, "org_id", None)
    deleted = await ContractRepository.delete_contract(contract_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="Contract not found")

    if org_id:
        await log_activity(
            org_id=org_id,
            actor_id=str(user.id),
            action_type="contract.deleted",
            target_type="contract",
            target_id=str(contract_id),
            metadata={},
        )
    return {"message": "Contract deleted successfully"}