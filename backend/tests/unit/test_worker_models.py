"""The worker initializes Beanie with its own model list (it's a separate
process from the API). The shared `db` test fixture initializes every model,
so a model missing from the worker's list never fails an integration test —
it only crashes the real worker. This pins the list to what the job path
touches."""
from app.models.activity import ActivityLog
from app.models.documentUploaded import ContractDocument
from app.models.integrations import Integration, IntegrationSyncLog
from app.models.job import ProcessingJob
from app.models.notification import Notification, NotificationPreferences
from app.models.organization import Membership, Organization
from app.models.policy import Template
from app.models.user import User
from app.worker import WORKER_DOCUMENT_MODELS

# services/jobs.py writes ProcessingJob + ContractDocument, logs every stage
# transition (log_activity -> ActivityLog), notifies the creator
# (Notification/Preferences/User), resolves org roles (Organization/
# Membership), reads selected policies (Template) and fires webhooks
# (Integration/IntegrationSyncLog).
JOB_PATH_MODELS = {
    ActivityLog,
    ContractDocument,
    ProcessingJob,
    Notification,
    NotificationPreferences,
    User,
    Organization,
    Membership,
    Template,
    Integration,
    IntegrationSyncLog,
}


def test_worker_initializes_every_model_the_job_path_touches():
    missing = {m.__name__ for m in JOB_PATH_MODELS - set(WORKER_DOCUMENT_MODELS)}
    assert not missing, f"add to app/worker.py WORKER_DOCUMENT_MODELS: {sorted(missing)}"
