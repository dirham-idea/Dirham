from app.dto.policy import ClauseResponse
from app.dto.risk import ClassifiedClause
from fastapi import Depends, FastAPI, HTTPException, Request
from contextlib import asynccontextmanager
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from qdrant_client import AsyncQdrantClient
from app.config import settings
from pymongo import AsyncMongoClient
from beanie import init_beanie
from app.minio import init_minio_client
from app.models.notification import Notification, NotificationPreferences
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.httpsredirect import HTTPSRedirectMiddleware
from app.exceptions import HTTPBaseException
from app.logger import logger
from app.api.analytics import router as analytics_router
from app.api.policy import router as policy_router
from app.models.policy import Template
from app.services.embedding import TextDocumentProcessor
from app.services.law_graph import LawGraph
from app.api.contract import router as contract_router
from app.api.owner_feedback import router as owner_feedback_router
from app.api.jurisdictions import router as jurisdictions_router
from app.api.suggestions import router as suggestions_router
from app.api.auth import router as auth_router
from app.api.jobs import router as jobs_router
from app.api.law import router as law_router
from app.api.drafting import router as drafting_router
from app.deps.deps import get_current_user
from app.models.documentUploaded import ContractDocument
from app.models.job import ProcessingJob
from app.models.organization import Invite, Membership, Organization
from app.api.organizations import router as organizations_router
from app.models.activity import ActivityLog
from app.models.contract_version import ContractVersion
from app.models.contract_analysis import ContractAnalysis
from app.models.review_round import ReviewRound
from app.models.owner_feedback import FindingDecision, OwnerRequirement
from app.models.integrations import Integration, IntegrationSyncLog
from app.api.activity import router as activity_router, contract_activity_router
from app.models.comment import Comment
from app.api.comments import router as comments_router
from app.api.notifications import router as notifications_router
from app.models.approval import Approval
from app.api.approvals import router as approvals_router, my_approvals_router
from app.models.presence import ContractPresence
from app.api.presence import router as presence_router
from app.models.settings import OrgSettings, UserSettings
from app.api.settings import router as settings_router
from app.api.integrations import router as integrations_router
from app.api.collab import router as collab_router
from app.services.collab import get_collab_server
from app.models.user import User
from app.services.jetstream import close_jetstream, get_jetstream
from app.services.rule_engine import RuleEngineService
from app.api.health import router as health_router
from app.api.chat import router as chat_router
from app.api.legal_cases import router as legal_cases_router
from app.models.legal_case import LegalCase
from app.api.projects import router as projects_router
from app.api.demo import router as demo_router
from app.models.project import Project
from app.api.handoffs import router as handoffs_router
from app.models.lawyer_handoff import LawyerHandoff
from app.api.vault import router as vault_router
from app.models.vault import VaultDocument
from app.services.mcp_bridge import mcp as mcp_bridge



mongo_client:AsyncMongoClient = AsyncMongoClient(settings.MONGO_URI)
mongo_db = mongo_client[settings.MONGO_DB]



async def init_mongo():
    await init_beanie(database=mongo_db, document_models=[ Notification,NotificationPreferences,Template,ContractDocument,User,ProcessingJob,Organization,Membership,Invite,ActivityLog,ContractVersion,ContractAnalysis,ReviewRound,FindingDecision,OwnerRequirement,Comment,Approval,ContractPresence,UserSettings,OrgSettings,Integration,IntegrationSyncLog,Project,LegalCase,LawyerHandoff,VaultDocument])

async def init_qdrant():
    client =AsyncQdrantClient(url=settings.QDRANT_URL, port=6333)
    return client


# Built once here (not inline at mount time) so `mcp_bridge.session_manager`
# below refers to the same session manager the mounted ASGI app actually
# uses — the SDK creates it lazily on this call and errors if accessed
# before it.
mcp_bridge_asgi = mcp_bridge.streamable_http_app(stateless_http=True)


@asynccontextmanager
async def lifespan(app: FastAPI):
    client = await init_qdrant()
    await init_mongo()
    await init_minio_client(
        minio_host=settings.MINIO_HOST,
        minio_port=settings.MINIO_PORT,
        minio_root_user=settings.MINIO_ROOT_USER,
        minio_root_password=settings.MINIO_ROOT_PASSWORD
    )
    await TextDocumentProcessor.init(client)
    # Law graph (#23): logs and carries on if Neo4j is down or unconfigured.
    await LawGraph.init()
    # Establishes the connection and ensures the JOBS stream exists so the
    # very first extract-clauses/compliance-check request doesn't pay that
    # setup cost (and so a misconfigured NATS_URL fails fast at startup
    # instead of on the first job a user submits).
    await get_jetstream()
    # Two long-lived task groups share the app's lifetime:
    # - the MCP bridge's ASGI app (mounted below) needs its session manager
    #   running, which `app.mount()` alone doesn't start;
    # - FR-COL-08's collaborative-editing room server — `async with` (not a
    #   bare `.start()`, which blocks until stopped) is that library's
    #   documented pattern.
    async with mcp_bridge.session_manager.run(), get_collab_server():
        yield
    await close_jetstream()
    await LawGraph.close()



app = FastAPI(
    lifespan=lifespan,
    # Single-domain deploys serve the API under a subpath (e.g. nginx maps
    # https://derham.serveirc.com/api/ -> backend /) and strip the prefix
    # before proxying. root_path keeps generated URLs (OpenAPI docs) correct
    # there; empty (direct) serving is unaffected. See API_ROOT_PATH.
    root_path=settings.API_ROOT_PATH,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.allowed_origins_list,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS", "PATCH"],
    allow_headers=[
        "Content-Type",
        "Authorization",
        "Accept",
        "X-Requested-With",
        "Access-Control-Allow-Origin",
        "Access-Control-Allow-Headers",
        "Access-Control-Allow-Methods",
    ],
    expose_headers=["Content-Type", "Content-Length", "X-Total-Count"],
)
# app.add_middleware(HTTPSRedirectMiddleware)

@app.exception_handler(HTTPBaseException)
async def http_exception_handler(request: Request, exc: HTTPBaseException):
    return JSONResponse(
        status_code=exc.code,
        content={
            "error": {
                "message": exc.message,
                "code": exc.code,
                "extra_details": exc.extra_details
            }
        }
    )

@app.exception_handler(HTTPException)
async def fastapi_http_exception_handler(request: Request, exc: HTTPException):
    return JSONResponse(
        status_code=exc.status_code,
        content={
            "error": {
                "message": exc.detail,
                "code": exc.status_code
            }
        }
    )
    
@app.exception_handler(Exception)
async def general_exception_handler(request: Request, exc: Exception):
    logger.error(f"Unhandled exception: {exc}", exc_info=True)
    return JSONResponse(
        status_code=500,
        content={
            "error": {
                "message": "Internal server error",
                "code": 500
            }
        }
    )

app.mount("/static", StaticFiles(directory="app/static"), name="static")
# Not gated by Depends(get_current_user) — Hermes calls this directly (never
# through the user's browser cookie), authorized per-tool-call by its own
# identity-token header instead (see services/mcp_bridge.py, FR-AI-10).
app.mount("/mcp-bridge", mcp_bridge_asgi)

app.include_router(auth_router)
app.include_router(organizations_router, dependencies=[Depends(get_current_user)])
app.include_router(activity_router, dependencies=[Depends(get_current_user)])
app.include_router(contract_activity_router, dependencies=[Depends(get_current_user)])
app.include_router(comments_router, dependencies=[Depends(get_current_user)])
app.include_router(notifications_router, dependencies=[Depends(get_current_user)])
app.include_router(approvals_router, dependencies=[Depends(get_current_user)])
app.include_router(my_approvals_router, dependencies=[Depends(get_current_user)])
app.include_router(presence_router, dependencies=[Depends(get_current_user)])
app.include_router(settings_router, dependencies=[Depends(get_current_user)])
app.include_router(integrations_router, dependencies=[Depends(get_current_user)])
# No shared `Depends(get_current_user)` here — that dependency is typed for
# an HTTP `Request`, which doesn't exist in a WebSocket connection's scope.
# collab_endpoint authenticates the same session cookie manually instead.
app.include_router(collab_router)
app.include_router(contract_router, dependencies=[Depends(get_current_user)])
app.include_router(owner_feedback_router, dependencies=[Depends(get_current_user)])
app.include_router(jurisdictions_router, dependencies=[Depends(get_current_user)])
app.include_router(jobs_router, dependencies=[Depends(get_current_user)])
app.include_router(law_router, dependencies=[Depends(get_current_user)])
app.include_router(drafting_router, dependencies=[Depends(get_current_user)])
app.include_router(chat_router, dependencies=[Depends(get_current_user)])
app.include_router(legal_cases_router, dependencies=[Depends(get_current_user)])
app.include_router(projects_router, dependencies=[Depends(get_current_user)])
app.include_router(demo_router, dependencies=[Depends(get_current_user)])
app.include_router(handoffs_router, dependencies=[Depends(get_current_user)])
# app.include_router(coupons_router)
# app.include_router(brands_router)
# app.include_router(categorie_router)
app.include_router(analytics_router, dependencies=[Depends(get_current_user)])
app.include_router(policy_router, dependencies=[Depends(get_current_user)])
app.include_router(suggestions_router, dependencies=[Depends(get_current_user)])
app.include_router(health_router)
# API key instead of the session cookie: see deps/api_key.py (FR-INT-05).
app.include_router(vault_router)

