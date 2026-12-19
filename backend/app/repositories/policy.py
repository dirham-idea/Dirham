import re
from typing import List, Optional
from beanie import PydanticObjectId
from beanie.operators import Or, RegEx
from datetime import datetime
from app.models.policy import Template,  PoStatus  ,Clause, IndexStatus
from app.dto.policy import TemplateCreateSchema, TemplateUpdateSchema, TemplateFacetsSchema
from app.exceptions import HTTPBaseException
from app.logger import logger
from app.services.embedding import TextDocumentProcessor


async def record_index_status(template: Template, error: Optional[str] = None) -> None:
    """Store whether the policy's clauses reached the index (#46)."""
    status = IndexStatus.FAILED if error else IndexStatus.INDEXED
    await template.set({Template.index_status: status, Template.index_error: error})


async def _reindex(template: Template) -> None:
    """Re-embed a saved template (FR-POL-02). The save itself already
    succeeded, so an embedder outage doesn't fail the request: it is logged
    (never the clause text) and stored on the policy as `index_status:
    failed`, which the UI shows and the compliance endpoint refuses (#46).
    Saving again, or `make policies-reindex`, repairs the index."""
    try:
        await TextDocumentProcessor.embed_template(template)
    except HTTPBaseException as e:
        logger.error("[policy] template %s saved but not indexed: %s", template.id, e.message)
        await record_index_status(template, e.message)
        return
    await record_index_status(template)


class TemplateRepository:

    @staticmethod
    async def create(template: Template) -> Template:
        try :
            template= await template.insert()
            await _reindex(template)
            return template
        except Exception as e :
            raise e

    @staticmethod
    async def get_by_id(template_id: str) -> Optional[Template]:
        return await Template.get(template_id)

    @staticmethod
    async def get_by_country_and_type(country: str, policy_type: str) -> Optional[Template]:
        return await Template.find_one(
            (Template.country == country) & (Template.policy_type == policy_type) & (Template.status == PoStatus.ACTIVE)
        )

    @staticmethod
    async def list_templates(
        country: Optional[str] = None,
        policy_type: Optional[str] = None,
        q: Optional[str] = None,
        status: Optional[PoStatus] = None,
        created_by: Optional[str] = None,
        created_by_in: Optional[List[str]] = None,
    ) -> List[Template]:
        query = Template.find({})
        if country:
            query = query.find(Template.country == country)
        if policy_type:
            query = query.find(Template.policy_type == policy_type)
        if status:
            query = query.find(Template.status == status)
        else:
            query = query.find(Template.status != PoStatus.DELETED)
        if created_by:
            # Scopes to "my library" (the caller's own created/imported
            # policies) — omitted entirely for the global discovery browse.
            query = query.find(Template.created_by == created_by)
        if created_by_in is not None:
            # The shared library: the caller's, their teammates' and the
            # starter policies (services/policy_access.py).
            query = query.find({"created_by": {"$in": created_by_in}})
        if q:
            # Escape so a literal substring search can't be broken (e.g. an
            # unmatched "[") or turned into an expensive regex pattern.
            escaped_q = re.escape(q)
            query = query.find(
                Or(RegEx(Template.name, escaped_q, "i"), RegEx(Template.description, escaped_q, "i"))
            )
        return await query.to_list()

    @staticmethod
    async def get_facets() -> TemplateFacetsSchema:
        templates = await Template.find(Template.status != PoStatus.DELETED).to_list()
        countries = sorted({t.country for t in templates if t.country})
        policy_types = sorted({t.policy_type for t in templates if t.policy_type})
        return TemplateFacetsSchema(countries=countries, policy_types=policy_types)

    @staticmethod
    async def import_template(source_policy_id: str, custom_name: str, created_by: str) -> Optional[Template]:
        source = await Template.get(source_policy_id)
        if not source:
            return None
        cloned_clauses = [
            Clause(
                title=c.title,
                text=c.text,
                numeric_limits=c.numeric_limits,
                mandatory=c.mandatory,
            )
            for c in source.clauses
        ]
        clone = Template(
            name=custom_name,
            country=source.country,
            policy_type=source.policy_type,
            description=source.description,
            clauses=cloned_clauses,
            created_by=created_by,
            status=PoStatus.ACTIVE,
            source_policy_id=str(source.id),
        )
        return await TemplateRepository.create(clone)

    @staticmethod
    async def update(template_id: str, update_data: TemplateUpdateSchema) -> Optional[Template]:
        update_dict = update_data.dict(exclude_unset=True)
        update_dict['updated_at'] = datetime.utcnow()
        template = await Template.get(template_id)
        if template:
            # Auto-increment version on every update
            template.version += 1
            update_dict['version'] = template.version
            await template.update({"$set": update_dict})
            template = await Template.get(template_id)
            await _reindex(template)
            return template
        return None

    @staticmethod
    async def soft_delete(template_id: str) -> bool:
        template = await Template.get(template_id)
        if template:
            template.status = PoStatus.DELETED
            template.updated_at = datetime.utcnow()
            await template.save()
            try:
                await TextDocumentProcessor.delete_template(str(template.id))
            except HTTPBaseException as e:
                logger.error("[policy] template %s deleted but its index points remain: %s", template.id, e.message)
            return True
        return False
