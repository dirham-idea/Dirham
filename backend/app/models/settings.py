from beanie import Document


# One document per user; a missing document means "use defaults" — same
# convention as NotificationPreferences (app/models/notification.py).
class UserSettings(Document):
    user_id: str
    language: str = "en"
    timezone: str = "utc"

    class Settings:
        name = "user_settings"


# One document per org. default_policy_id is validated against the
# caller's own active policy library at write time (see
# services/settings.py) — it is not itself an auth boundary.
class OrgSettings(Document):
    org_id: str
    default_policy_id: str | None = None
    approval_workflow: str = "standard"
    retention_days: int = 365
    # FR-REV-07: refuse approval while a critical finding of the current
    # version has no owner decision.
    require_decisions_on_critical: bool = False

    class Settings:
        name = "org_settings"
