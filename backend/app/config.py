import base64
import hashlib
import hmac
import os
import secrets
from pathlib import Path
from typing import List
from dotenv import load_dotenv

# Load root .env first (works whether uvicorn starts in repo root or backend/), then any local .env
_ROOT_ENV = Path(__file__).resolve().parents[2] / ".env"
if _ROOT_ENV.exists():
    load_dotenv(_ROOT_ENV)
load_dotenv()

PLACEHOLDER_SECRETS = {
    "",
    "replace-with-internal-shared-secret-between-nextjs-and-fastapi",
    "your-shared-api-secret",
}


class Settings:
    """Application configuration loaded from environment variables."""

    def __init__(self) -> None:
        raw_emails = os.getenv(
            "ALLOWED_EMAILS",
            "m.thompson06@gmail.com,matt@matthewgurrola.com,spouse@example.com",
        )
        self.allowed_emails: List[str] = [
            e.strip().lower() for e in raw_emails.split(",") if e.strip()
        ]
        self.shared_api_secret: str = os.getenv("SHARED_API_SECRET", "").strip()
        self.dev_bypass_auth: bool = (
            os.getenv("NEXT_PUBLIC_DEV_BYPASS_AUTH", "false").lower() == "true"
        )
        self.auto_seed_demo_data: bool = (
            os.getenv("AUTO_SEED_DEMO_DATA", "false").lower() == "true"
        )

        # Gemini settings
        self.gemini_api_key: str = os.getenv("GEMINI_API_KEY", "").strip()
        self.gemini_model: str = os.getenv("GEMINI_MODEL", "gemini-3.1-pro-preview").strip()

        # Plaid API settings (https://plaid.com/docs/api/)
        self.plaid_client_id: str = os.getenv("PLAID_CLIENT_ID", "").strip()
        self.plaid_secret: str = os.getenv("PLAID_SECRET", "").strip()
        self.plaid_env: str = os.getenv("PLAID_ENV", "sandbox").strip().lower()
        self.plaid_products: List[str] = [
            p.strip()
            for p in os.getenv("PLAID_PRODUCTS", "transactions").split(",")
            if p.strip()
        ]
        self.plaid_country_codes: List[str] = [
            c.strip().upper()
            for c in os.getenv("PLAID_COUNTRY_CODES", "US").split(",")
            if c.strip()
        ]
        self.plaid_redirect_uri: str = os.getenv("PLAID_REDIRECT_URI", "").strip()
        try:
            raw_days = int(os.getenv("PLAID_DAYS_REQUESTED", "730").strip())
        except ValueError:
            raw_days = 730
        self.plaid_days_requested: int = max(1, min(raw_days, 730))
        try:
            raw_interval = float(os.getenv("PLAID_SYNC_INTERVAL_HOURS", "6").strip())
        except ValueError:
            raw_interval = 6.0
        self.plaid_sync_interval_hours: float = max(0.0, raw_interval)

        # Database settings
        self.database_url: str = os.getenv(
            "DATABASE_URL", "sqlite:///./data/household_budget.db"
        )

    @property
    def enforce_shared_secret(self) -> bool:
        return self.shared_api_secret not in PLACEHOLDER_SECRETS

    @property
    def plaid_base_url(self) -> str:
        env_map = {
            "sandbox": "https://sandbox.plaid.com",
            "development": "https://development.plaid.com",
            "production": "https://production.plaid.com",
        }
        return env_map.get(self.plaid_env, "https://sandbox.plaid.com")

    @property
    def plaid_configured(self) -> bool:
        return bool(
            self.plaid_client_id
            and self.plaid_secret
            and self.plaid_client_id != "your-plaid-client-id"
            and self.plaid_secret != "your-plaid-secret"
        )


settings = Settings()


def _derive_encryption_key() -> bytes:
    """Derive a 32-byte key from SHARED_API_SECRET (or fallback local key) for encrypting Plaid access tokens at rest."""
    secret_material = (
        settings.shared_api_secret
        if settings.shared_api_secret
        else "household-budget-default-local-key"
    )
    return hashlib.sha256(f"plaid-token-key:{secret_material}".encode("utf-8")).digest()


def _keystream(key: bytes, nonce: bytes, length: int) -> bytes:
    out = bytearray()
    counter = 0
    while len(out) < length:
        block = hmac.new(
            key, nonce + counter.to_bytes(4, "big"), hashlib.sha256
        ).digest()
        out.extend(block)
        counter += 1
    return bytes(out[:length])


def encrypt_access_token(plaintext: str) -> str:
    """
    Encrypt a Plaid access_token at rest using authenticated HMAC-SHA256 CTR stream + MAC tag.
    Prefixed with 'enc:v1:' so plaintext/demo tokens can be distinguished seamlessly.
    """
    if not plaintext or plaintext.startswith("enc:v1:") or plaintext.startswith("demo-local-token"):
        return plaintext
    key = _derive_encryption_key()
    nonce = secrets.token_bytes(16)
    pt_bytes = plaintext.encode("utf-8")
    stream = _keystream(key, nonce, len(pt_bytes))
    ciphertext = bytes(a ^ b for a, b in zip(pt_bytes, stream))
    mac = hmac.new(key, b"enc:v1:" + nonce + ciphertext, hashlib.sha256).digest()[:16]
    blob = base64.urlsafe_b64encode(nonce + mac + ciphertext).decode("ascii")
    return f"enc:v1:{blob}"


def decrypt_access_token(stored: str) -> str:
    """Decrypt an 'enc:v1:' Plaid access_token from the database."""
    if not stored or not stored.startswith("enc:v1:"):
        return stored
    key = _derive_encryption_key()
    raw = base64.urlsafe_b64decode(stored[len("enc:v1:"):].encode("ascii"))
    nonce, mac, ciphertext = raw[:16], raw[16:32], raw[32:]
    expected_mac = hmac.new(
        key, b"enc:v1:" + nonce + ciphertext, hashlib.sha256
    ).digest()[:16]
    if not hmac.compare_digest(mac, expected_mac):
        raise ValueError(
            "Unable to decrypt Plaid access_token: SHARED_API_SECRET changed since this bank was linked. Please re-link the institution."
        )
    stream = _keystream(key, nonce, len(ciphertext))
    pt_bytes = bytes(a ^ b for a, b in zip(ciphertext, stream))
    return pt_bytes.decode("utf-8")
