from cryptography.fernet import Fernet

from app.config import settings
from app.logger import logger

_fernet: Fernet | None = None
_warned = False


def _get_fernet() -> Fernet:
    """Lazily builds the Fernet instance encrypting integration secrets.

    Falls back to a random per-process key when INTEGRATION_ENCRYPTION_KEY
    isn't set, so dev/test work with zero config — but that key doesn't
    survive a restart, so anything encrypted with it becomes undecryptable
    the moment the process restarts. Warn once rather than silently
    degrading (PRD NFR-01's spirit: never make a real gap look fine)."""
    global _fernet, _warned
    if _fernet is None:
        key = settings.INTEGRATION_ENCRYPTION_KEY
        if not key:
            key = Fernet.generate_key().decode()
            if not _warned:
                logger.warning(
                    "INTEGRATION_ENCRYPTION_KEY not set — using an ephemeral "
                    "key for this process. Integration credentials will stop "
                    "decrypting after a restart. Set a persistent key in "
                    "production (see .env.example)."
                )
                _warned = True
        _fernet = Fernet(key.encode())
    return _fernet


def encrypt(value: str) -> str:
    return _get_fernet().encrypt(value.encode()).decode()


def decrypt(value: str) -> str:
    return _get_fernet().decrypt(value.encode()).decode()
