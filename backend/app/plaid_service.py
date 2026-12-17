import asyncio
import hashlib
import logging
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

import httpx
from sqlalchemy.orm import Session

logger = logging.getLogger(__name__)

REAUTH_ERROR_CODES = {
    "ITEM_LOGIN_REQUIRED",
    "INVALID_ACCESS_TOKEN",
    "USER_PERMISSION_REVOKED",
    "ITEM_LOCKED",
    "PENDING_EXPIRATION",
}


class PlaidApiError(RuntimeError):
    """Structured error raised when Plaid API returns a 4xx/5xx error."""

    def __init__(
        self,
        status_code: int,
        endpoint: str,
        error_code: str = "",
        error_type: str = "",
        error_message: str = "",
        display_message: Optional[str] = None,
    ) -> None:
        self.status_code = status_code
        self.endpoint = endpoint
        self.error_code = error_code
        self.error_type = error_type
        self.error_message = error_message
        self.display_message = display_message
        detail = display_message or error_message or "Unknown Plaid API error"
        code_prefix = f"[{error_code}] " if error_code else ""
        super().__init__(f"Plaid API error ({status_code}) on {endpoint}: {code_prefix}{detail}")

    @property
    def requires_reauth(self) -> bool:
        return self.error_code in REAUTH_ERROR_CODES

from app.config import decrypt_access_token, encrypt_access_token, settings
from app.database import (
    BudgetCategory,
    MerchantRule,
    PlaidAccount,
    PlaidItem,
    SessionLocal,
    Transaction,
)

# Mapping from Plaid's personal_finance_category (detailed / primary) to default Household Categories
PLAID_DETAILED_CATEGORY_MAP: Dict[str, str] = {
    "FOOD_AND_DRINK_GROCERIES": "Groceries",
    "FOOD_AND_DRINK_RESTAURANT": "Dining Out",
    "FOOD_AND_DRINK_FAST_FOOD": "Dining Out",
    "FOOD_AND_DRINK_COFFEE": "Dining Out",
    "FOOD_AND_DRINK_BAR": "Dining Out",
    "RENT_AND_UTILITIES_RENT": "Mortgage / Rent",
    "LOAN_PAYMENTS_MORTGAGE_PAYMENT": "Mortgage / Rent",
    "RENT_AND_UTILITIES_GAS_AND_ELECTRICITY": "Utilities & Internet",
    "RENT_AND_UTILITIES_INTERNET_AND_CABLE": "Utilities & Internet",
    "RENT_AND_UTILITIES_WATER": "Utilities & Internet",
    "RENT_AND_UTILITIES_TELEPHONE": "Utilities & Internet",
    "TRANSPORTATION_GAS": "Gas & Auto",
    "TRANSPORTATION_PARKING": "Gas & Auto",
    "TRANSPORTATION_PUBLIC_TRANSIT": "Gas & Auto",
    "TRANSPORTATION_TAXI_AND_RIDE_SHARES": "Gas & Auto",
    "GENERAL_MERCHANDISE_SUPERSTORES": "Shopping & Household",
    "GENERAL_MERCHANDISE_ONLINE_MARKETPLACES": "Shopping & Household",
    "GENERAL_MERCHANDISE_CLOTHING_AND_ACCESSORIES": "Shopping & Household",
    "GENERAL_MERCHANDISE_HOME_IMPROVEMENT": "Shopping & Household",
    "ENTERTAINMENT_TV_AND_MOVIES": "Subscriptions",
    "ENTERTAINMENT_MUSIC_AND_AUDIO": "Subscriptions",
    "GENERAL_SERVICES_SUBSCRIPTION": "Subscriptions",
    "MEDICAL_GYMS_AND_FITNESS_CENTERS": "Healthcare & Fitness",
    "MEDICAL_PHARMACIES_AND_SUPPLEMENTS": "Healthcare & Fitness",
    "MEDICAL_PRIMARY_CARE": "Healthcare & Fitness",
    "INCOME_WAGES": "Paycheck / Income",
    "INCOME_DIVIDENDS": "Paycheck / Income",
    "INCOME_OTHER_INCOME": "Paycheck / Income",
    "TRANSFER_IN_ACCOUNT_TRANSFER": "Transfer / Credit Card Payment",
    "TRANSFER_OUT_ACCOUNT_TRANSFER": "Transfer / Credit Card Payment",
    "LOAN_PAYMENTS_CREDIT_CARD_PAYMENT": "Transfer / Credit Card Payment",
}

PLAID_PRIMARY_CATEGORY_MAP: Dict[str, str] = {
    "FOOD_AND_DRINK": "Dining Out",
    "RENT_AND_UTILITIES": "Utilities & Internet",
    "TRANSPORTATION": "Gas & Auto",
    "GENERAL_MERCHANDISE": "Shopping & Household",
    "HOME_IMPROVEMENT": "Shopping & Household",
    "ENTERTAINMENT": "Subscriptions",
    "MEDICAL": "Healthcare & Fitness",
    "PERSONAL_CARE": "Healthcare & Fitness",
    "TRAVEL": "Moving / Boston Relocation",
    "INCOME": "Paycheck / Income",
    "TRANSFER_IN": "Transfer / Credit Card Payment",
    "TRANSFER_OUT": "Transfer / Credit Card Payment",
    "LOAN_PAYMENTS": "Transfer / Credit Card Payment",
}

# Multi-category merchants where Plaid's default guess often needs household verification
AMBIGUOUS_MERCHANT_KEYWORDS: Tuple[str, ...] = (
    "target",
    "walmart",
    "amazon",
    "costco",
    "venmo",
    "zelle",
    "paypal",
    "unknown",
)


def classify_plaid_transaction(
    db: Session,
    merchant_name: str,
    raw_name: str,
    amount: float,
    plaid_primary: str,
    plaid_detailed: str,
    plaid_confidence: str,
) -> Tuple[str, str, bool]:
    """
    Determine (household_category, category_source, needs_review) for an incoming Plaid transaction.
    Priority:
      1. Active MerchantRule match -> category_source='rule', needs_review=False
      2. Plaid personal_finance_category detailed/primary map -> category_source='plaid'
      3. Flag needs_review=True if confidence is LOW/MEDIUM, category is Uncategorized,
         or merchant is a multi-purpose ambiguous store without a specific rule.
    """
    search_target = f"{merchant_name} {raw_name}".strip().lower()
    rules = db.query(MerchantRule).order_by(MerchantRule.id.asc()).all()
    for rule in rules:
        pattern = rule.merchant_pattern.strip().lower()
        if pattern and pattern in search_target:
            return rule.category_name, "rule", False

    primary_upper = (plaid_primary or "").strip().upper()
    detailed_upper = (plaid_detailed or "").strip().upper()
    confidence_upper = (plaid_confidence or "HIGH").strip().upper()

    mapped_category = PLAID_DETAILED_CATEGORY_MAP.get(
        detailed_upper
    ) or PLAID_PRIMARY_CATEGORY_MAP.get(primary_upper)

    if not mapped_category:
        if amount < 0:
            mapped_category = "Paycheck / Income"
        else:
            mapped_category = "Uncategorized"

    is_ambiguous_merchant = any(
        kw in search_target for kw in AMBIGUOUS_MERCHANT_KEYWORDS
    )
    is_low_confidence = confidence_upper in ("LOW", "MEDIUM", "UNKNOWN", "")
    needs_review = (
        mapped_category == "Uncategorized"
        or is_low_confidence
        or is_ambiguous_merchant
    )

    return mapped_category, "plaid", needs_review


class PlaidService:
    """
    Manages Plaid Link token creation, public token exchange, incremental
    /transactions/sync cursor synchronization, local SQLite/Postgres persistence,
    and transaction categorization / monthly cashflow analytics.
    """

    def __init__(self) -> None:
        self._last_sync_at: Optional[datetime] = None

    def get_sync_status(self, db: Optional[Session] = None) -> Dict[str, Any]:
        close_db = False
        if db is None:
            db = SessionLocal()
            close_db = True
        try:
            items_count = db.query(PlaidItem).count()
            accounts_count = db.query(PlaidAccount).count()
            txns_count = db.query(Transaction).count()
            review_count = (
                db.query(Transaction)
                .filter(Transaction.needs_review.is_(True))
                .count()
            )
            rules_count = db.query(MerchantRule).count()
            return {
                "plaid_configured": settings.plaid_configured,
                "plaid_env": settings.plaid_env,
                "redirect_uri_configured": bool(settings.plaid_redirect_uri),
                "days_requested": settings.plaid_days_requested,
                "sync_interval_hours": settings.plaid_sync_interval_hours,
                "linked_items_count": items_count,
                "accounts_count": accounts_count,
                "transactions_count": txns_count,
                "needs_review_count": review_count,
                "merchant_rules_count": rules_count,
                "last_sync_at": (
                    self._last_sync_at.isoformat() if self._last_sync_at else None
                ),
            }
        finally:
            if close_db:
                db.close()

    async def _plaid_post(self, endpoint: str, payload: Dict[str, Any]) -> Dict[str, Any]:
        """Send an authenticated POST request to the configured Plaid API environment."""
        if not settings.plaid_configured:
            raise ValueError(
                "Plaid API credentials (PLAID_CLIENT_ID and PLAID_SECRET) are not configured in .env."
            )
        body = {
            "client_id": settings.plaid_client_id,
            "secret": settings.plaid_secret,
            **payload,
        }
        url = f"{settings.plaid_base_url}{endpoint}"
        async with httpx.AsyncClient(timeout=30.0) as client:
            resp = await client.post(url, json=body)
            if resp.status_code >= 400:
                error_code = ""
                error_type = ""
                error_message = resp.text
                display_message = None
                try:
                    err_json = resp.json()
                    error_code = str(err_json.get("error_code") or "")
                    error_type = str(err_json.get("error_type") or "")
                    error_message = str(err_json.get("error_message") or resp.text)
                    display_message = err_json.get("display_message")
                except Exception:
                    pass
                raise PlaidApiError(
                    status_code=resp.status_code,
                    endpoint=endpoint,
                    error_code=error_code,
                    error_type=error_type,
                    error_message=error_message,
                    display_message=display_message,
                )
            return resp.json()

    async def create_link_token(
        self,
        user_email: str,
        user_name: str,
        db: Optional[Session] = None,
        item_db_id: Optional[int] = None,
    ) -> Dict[str, Any]:
        """
        Create a Plaid Link token (/link/token/create) for the Next.js frontend modal.
        Supports both linking new institutions (with up to 730 days history) and Link Update Mode.
        """
        mode = "update" if item_db_id is not None else "create"
        if not settings.plaid_configured:
            return {
                "link_token": "",
                "plaid_env": settings.plaid_env,
                "plaid_configured": False,
                "redirect_uri": settings.plaid_redirect_uri or None,
                "mode": mode,
            }

        if (
            settings.plaid_env == "production"
            and settings.plaid_redirect_uri
            and not settings.plaid_redirect_uri.startswith("https://")
        ):
            raise ValueError(
                "PLAID_REDIRECT_URI must use https:// in Plaid Limited Production / Production "
                "(e.g., https://budget.yourdomain.com/plaid-oauth)."
            )

        # Plaid rejects PII (like raw email addresses) in user.client_user_id;
        # derive a deterministic, opaque identifier from the normalized email.
        normalized_email = (user_email or "").strip().lower()
        client_user_id = (
            f"hh-{hashlib.sha256(normalized_email.encode('utf-8')).hexdigest()}"
            if normalized_email
            else "household-partner"
        )

        payload: Dict[str, Any] = {
            "user": {
                "client_user_id": client_user_id,
            },
            "client_name": "Household Budget Analyst",
            "country_codes": settings.plaid_country_codes,
            "language": "en",
        }

        if settings.plaid_redirect_uri:
            payload["redirect_uri"] = settings.plaid_redirect_uri

        if item_db_id is not None and db is not None:
            item = db.query(PlaidItem).filter(PlaidItem.id == item_db_id).first()
            if not item:
                raise ValueError(f"PlaidItem #{item_db_id} not found")
            payload["access_token"] = decrypt_access_token(item.access_token)
        else:
            payload["products"] = settings.plaid_products
            if "transactions" in settings.plaid_products:
                payload["transactions"] = {
                    "days_requested": settings.plaid_days_requested
                }

        data = await self._plaid_post("/link/token/create", payload)
        return {
            "link_token": data["link_token"],
            "plaid_env": settings.plaid_env,
            "plaid_configured": True,
            "redirect_uri": settings.plaid_redirect_uri or None,
            "mode": mode,
        }

    def schedule_delayed_item_sync(self, item_db_id: int, delay_seconds: float = 35.0) -> None:
        """
        Schedule a one-shot background follow-up sync for a newly linked Plaid item.
        Real banks often need 15-60s after initial link before historical transactions are ready.
        """
        try:
            loop = asyncio.get_running_loop()
        except RuntimeError:
            return

        async def _delayed_sync() -> None:
            try:
                await asyncio.sleep(delay_seconds)
                with SessionLocal() as bg_db:
                    bg_item = bg_db.query(PlaidItem).filter(PlaidItem.id == item_db_id).first()
                    if bg_item and not bg_item.access_token.startswith("demo-local-token"):
                        res = await self.sync_plaid_item(bg_db, bg_item)
                        logger.info(
                            "Delayed follow-up sync for %s completed: %s",
                            bg_item.institution_name,
                            res,
                        )
            except asyncio.CancelledError:
                pass
            except Exception as exc:
                logger.warning("Delayed follow-up sync for item #%s failed: %s", item_db_id, exc)

        loop.create_task(_delayed_sync())

    async def exchange_public_token(
        self,
        db: Session,
        public_token: str,
        institution_name: str,
        institution_id: Optional[str],
        user_name: str,
    ) -> Dict[str, Any]:
        """Exchange a Plaid Link public_token for a permanent access_token, encrypt it at rest, and run initial sync."""
        data = await self._plaid_post(
            "/item/public_token/exchange",
            {"public_token": public_token},
        )
        access_token = data["access_token"]
        encrypted_token = encrypt_access_token(access_token)
        item_id = data["item_id"]

        existing = db.query(PlaidItem).filter(PlaidItem.item_id == item_id).first()
        if existing:
            existing.access_token = encrypted_token
            existing.institution_name = institution_name or existing.institution_name
            existing.needs_reauth = False
            existing.last_error = None
            item = existing
        else:
            item = PlaidItem(
                item_id=item_id,
                institution_id=institution_id,
                institution_name=institution_name or "Linked Bank",
                access_token=encrypted_token,
                sync_cursor="",
                created_by_name=user_name,
                needs_reauth=False,
                last_error=None,
            )
            db.add(item)
        db.commit()
        db.refresh(item)

        try:
            sync_summary = await self.sync_plaid_item(db, item)
        except PlaidApiError as exc:
            if exc.error_code == "PRODUCT_NOT_READY":
                sync_summary = {
                    "added": 0,
                    "modified": 0,
                    "removed": 0,
                    "mode": "plaid_live",
                    "pending_initial_history": True,
                }
            else:
                raise

        if sync_summary.get("pending_initial_history") or sync_summary.get("added", 0) == 0:
            self.schedule_delayed_item_sync(item.id, delay_seconds=35.0)

        return {
            "item_id": item.item_id,
            "institution_name": item.institution_name,
            "sync_summary": sync_summary,
        }

    async def sync_plaid_item(self, db: Session, item: PlaidItem) -> Dict[str, Any]:
        """
        Incrementally synchronize accounts and transactions for a single PlaidItem
        using Plaid's /accounts/get and cursor-based /transactions/sync endpoints.
        Preserves any user-customized categories or notes on modified transactions.
        """
        if item.access_token.startswith("demo-local-token"):
            item.last_synced_at = datetime.now(timezone.utc)
            db.commit()
            return {"added": 0, "modified": 0, "removed": 0, "mode": "demo_local"}

        raw_access_token = decrypt_access_token(item.access_token)
        if not item.access_token.startswith("enc:v1:"):
            item.access_token = encrypt_access_token(raw_access_token)
            db.flush()

        # 1. Refresh account balances
        try:
            acct_data = await self._plaid_post(
                "/accounts/get",
                {"access_token": raw_access_token},
            )
        except PlaidApiError as exc:
            if exc.requires_reauth:
                item.needs_reauth = True
                item.last_error = exc.display_message or exc.error_message
                db.commit()
            raise

        account_name_by_id: Dict[str, str] = {}
        for acct in acct_data.get("accounts", []):
            acct_id = acct["account_id"]
            acct_name = acct.get("name") or acct.get("official_name") or "Bank Account"
            account_name_by_id[acct_id] = acct_name
            balances = acct.get("balances") or {}
            existing_acct = (
                db.query(PlaidAccount)
                .filter(PlaidAccount.account_id == acct_id)
                .first()
            )
            if existing_acct:
                existing_acct.name = acct_name
                existing_acct.official_name = acct.get("official_name")
                existing_acct.type = acct.get("type") or "depository"
                existing_acct.subtype = acct.get("subtype") or "checking"
                existing_acct.mask = acct.get("mask")
                existing_acct.current_balance = float(balances.get("current") or 0.0)
                existing_acct.available_balance = (
                    float(balances["available"])
                    if balances.get("available") is not None
                    else None
                )
            else:
                db.add(
                    PlaidAccount(
                        account_id=acct_id,
                        item_id=item.item_id,
                        institution_name=item.institution_name,
                        name=acct_name,
                        official_name=acct.get("official_name"),
                        type=acct.get("type") or "depository",
                        subtype=acct.get("subtype") or "checking",
                        mask=acct.get("mask"),
                        current_balance=float(balances.get("current") or 0.0),
                        available_balance=(
                            float(balances["available"])
                            if balances.get("available") is not None
                            else None
                        ),
                        iso_currency_code=balances.get("iso_currency_code") or "USD",
                    )
                )
        db.flush()

        # 2. Paginate through /transactions/sync (with restart support for mutation during pagination)
        original_cursor = item.sync_cursor or ""
        cursor = original_cursor
        added_count = 0
        modified_count = 0
        removed_count = 0
        pending_initial_history = False

        for attempt in range(3):
            cursor = original_cursor
            has_more = True
            batch_added: List[Dict[str, Any]] = []
            batch_modified: List[Dict[str, Any]] = []
            batch_removed: List[Dict[str, Any]] = []
            restart_pagination = False

            while has_more:
                req_payload: Dict[str, Any] = {
                    "access_token": raw_access_token,
                    "count": 250,
                }
                if cursor:
                    req_payload["cursor"] = cursor

                try:
                    sync_data = await self._plaid_post("/transactions/sync", req_payload)
                except PlaidApiError as exc:
                    if exc.error_code == "TRANSACTIONS_SYNC_MUTATION_DURING_PAGINATION" and attempt < 2:
                        restart_pagination = True
                        break
                    if exc.error_code == "PRODUCT_NOT_READY":
                        pending_initial_history = True
                        has_more = False
                        break
                    if exc.requires_reauth:
                        item.needs_reauth = True
                        item.last_error = exc.display_message or exc.error_message
                        db.commit()
                    raise

                batch_added.extend(sync_data.get("added", []))
                batch_modified.extend(sync_data.get("modified", []))
                batch_removed.extend(sync_data.get("removed", []))

                cursor = sync_data.get("next_cursor") or cursor
                has_more = bool(sync_data.get("has_more", False))

            if restart_pagination:
                continue

            for raw_txn in batch_added:
                self._upsert_plaid_transaction(db, raw_txn, account_name_by_id)
                added_count += 1

            for raw_txn in batch_modified:
                self._upsert_plaid_transaction(db, raw_txn, account_name_by_id)
                modified_count += 1

            for rem in batch_removed:
                rem_id = rem.get("transaction_id")
                if rem_id:
                    existing_txn = (
                        db.query(Transaction)
                        .filter(Transaction.transaction_id == rem_id)
                        .first()
                    )
                    if existing_txn:
                        db.delete(existing_txn)
                        removed_count += 1
            break

        if not pending_initial_history:
            item.sync_cursor = cursor
        item.needs_reauth = False
        item.last_error = None
        item.last_synced_at = datetime.now(timezone.utc)
        self._last_sync_at = item.last_synced_at
        db.commit()

        return {
            "added": added_count,
            "modified": modified_count,
            "removed": removed_count,
            "mode": "plaid_live",
            "pending_initial_history": pending_initial_history,
        }

    async def sync_single_item_by_id(self, db: Session, item_db_id: int) -> Dict[str, Any]:
        """Sync a single PlaidItem by its database ID (also clears re-auth flags after Update Mode)."""
        item = db.query(PlaidItem).filter(PlaidItem.id == item_db_id).first()
        if not item:
            raise ValueError(f"PlaidItem #{item_db_id} not found")
        res = await self.sync_plaid_item(db, item)
        return {
            "status": "synced",
            "institution_name": item.institution_name,
            **res,
        }

    def _upsert_plaid_transaction(
        self,
        db: Session,
        raw_txn: Dict[str, Any],
        account_name_by_id: Dict[str, str],
    ) -> Transaction:
        txn_id = raw_txn["transaction_id"]
        acct_id = raw_txn.get("account_id") or "default_acct"
        acct_name = account_name_by_id.get(acct_id, "Linked Account")
        raw_name = (raw_txn.get("name") or "Transaction").strip()
        merchant_name = (raw_txn.get("merchant_name") or raw_name).strip()
        amount = float(raw_txn.get("amount") or 0.0)
        date_str = raw_txn.get("date") or datetime.now(timezone.utc).strftime("%Y-%m-%d")
        pending = bool(raw_txn.get("pending", False))

        pfc = raw_txn.get("personal_finance_category") or {}
        plaid_primary = pfc.get("primary") or ""
        plaid_detailed = pfc.get("detailed") or ""
        plaid_confidence = pfc.get("confidence_level") or "HIGH"

        existing = (
            db.query(Transaction)
            .filter(Transaction.transaction_id == txn_id)
            .first()
        )
        if existing:
            existing.date = date_str
            existing.name = raw_name
            existing.merchant_name = merchant_name
            existing.amount = amount
            existing.pending = pending
            existing.plaid_primary_category = plaid_primary
            existing.plaid_detailed_category = plaid_detailed
            existing.plaid_confidence = plaid_confidence
            # Only overwrite category if it wasn't customized by user/AI/rule
            if existing.category_source == "plaid":
                cat, source, review = classify_plaid_transaction(
                    db,
                    merchant_name=merchant_name,
                    raw_name=raw_name,
                    amount=amount,
                    plaid_primary=plaid_primary,
                    plaid_detailed=plaid_detailed,
                    plaid_confidence=plaid_confidence,
                )
                existing.category = cat
                existing.category_source = source
                existing.needs_review = review
            return existing

        cat, source, review = classify_plaid_transaction(
            db,
            merchant_name=merchant_name,
            raw_name=raw_name,
            amount=amount,
            plaid_primary=plaid_primary,
            plaid_detailed=plaid_detailed,
            plaid_confidence=plaid_confidence,
        )
        created = Transaction(
            transaction_id=txn_id,
            account_id=acct_id,
            account_name=acct_name,
            date=date_str,
            name=raw_name,
            merchant_name=merchant_name,
            amount=amount,
            iso_currency_code=raw_txn.get("iso_currency_code") or "USD",
            pending=pending,
            plaid_primary_category=plaid_primary,
            plaid_detailed_category=plaid_detailed,
            plaid_confidence=plaid_confidence,
            category=cat,
            category_source=source,
            needs_review=review,
            notes="",
        )
        db.add(created)
        return created

    async def sync_all_items(self, db: Session) -> Dict[str, Any]:
        """Sync all linked PlaidItems. Does not auto-seed demo data unless AUTO_SEED_DEMO_DATA=true."""
        items = db.query(PlaidItem).all()
        if not items:
            if settings.auto_seed_demo_data:
                seed_res = await self.seed_sandbox_or_demo_data(db, user_name="System")
                return {
                    "status": "seeded",
                    "items_synced": 1,
                    "added": seed_res.get("transactions_seeded", 0),
                    "modified": 0,
                    "removed": 0,
                    "synced_at": datetime.now(timezone.utc).isoformat(),
                    "mode": seed_res.get("mode", "demo_local"),
                }
            return {
                "status": "no_linked_banks",
                "items_synced": 0,
                "added": 0,
                "modified": 0,
                "removed": 0,
                "synced_at": datetime.now(timezone.utc).isoformat(),
                "mode": "none",
            }

        total_added = 0
        total_modified = 0
        total_removed = 0
        items_synced = 0
        errors: List[Dict[str, Any]] = []
        mode = "demo_local"
        for item in items:
            try:
                res = await self.sync_plaid_item(db, item)
                total_added += res["added"]
                total_modified += res["modified"]
                total_removed += res["removed"]
                items_synced += 1
                mode = res["mode"]
            except PlaidApiError as exc:
                logger.warning(
                    "Plaid sync failed for %s (%s): %s",
                    item.institution_name,
                    exc.error_code,
                    exc,
                )
                errors.append(
                    {
                        "item_id": item.item_id,
                        "institution_name": item.institution_name,
                        "error_code": exc.error_code,
                        "message": exc.display_message or exc.error_message or str(exc),
                        "needs_reauth": exc.requires_reauth,
                    }
                )
            except Exception as exc:
                logger.warning("Sync failed for %s: %s", item.institution_name, exc)
                errors.append(
                    {
                        "item_id": item.item_id,
                        "institution_name": item.institution_name,
                        "error_code": "",
                        "message": str(exc),
                        "needs_reauth": False,
                    }
                )

        now_iso = datetime.now(timezone.utc).isoformat()
        self._last_sync_at = datetime.now(timezone.utc)
        return {
            "status": "synced_with_errors" if errors else "synced",
            "items_synced": items_synced,
            "items_failed": len(errors),
            "added": total_added,
            "modified": total_modified,
            "removed": total_removed,
            "synced_at": now_iso,
            "mode": mode,
            "errors": errors,
        }

    async def remove_plaid_item(self, db: Session, item_db_id: int) -> Dict[str, Any]:
        """
        Unlink a PlaidItem (calling Plaid /item/remove if live) and remove its
        associated accounts and transactions from the local database.
        """
        item = db.query(PlaidItem).filter(PlaidItem.id == item_db_id).first()
        if not item:
            raise ValueError(f"PlaidItem #{item_db_id} not found")

        inst_name = item.institution_name
        is_demo = item.access_token.startswith("demo-local-token")
        if not is_demo and settings.plaid_configured:
            try:
                raw_token = decrypt_access_token(item.access_token)
                await self._plaid_post("/item/remove", {"access_token": raw_token})
            except Exception:
                pass

        accts = db.query(PlaidAccount).filter(PlaidAccount.item_id == item.item_id).all()
        acct_ids = [a.account_id for a in accts]

        txns_removed = 0
        if acct_ids:
            txns_removed = (
                db.query(Transaction)
                .filter(Transaction.account_id.in_(acct_ids))
                .delete(synchronize_session=False)
            )

        accts_removed = (
            db.query(PlaidAccount)
            .filter(PlaidAccount.item_id == item.item_id)
            .delete(synchronize_session=False)
        )
        db.delete(item)
        db.commit()
        return {
            "status": "removed",
            "institution_name": inst_name,
            "accounts_removed": accts_removed,
            "transactions_removed": txns_removed,
        }

    def purge_demo_data(self, db: Session) -> Dict[str, Any]:
        """Remove all sample/demo Plaid items, accounts, and transactions so only real bank data remains."""
        demo_items = (
            db.query(PlaidItem)
            .filter(
                (PlaidItem.item_id == "item_plaid_demo_household")
                | (PlaidItem.access_token.like("demo-local-token%"))
            )
            .all()
        )
        demo_item_ids = [i.item_id for i in demo_items]
        demo_accts = (
            db.query(PlaidAccount)
            .filter(
                (PlaidAccount.item_id.in_(demo_item_ids))
                | (PlaidAccount.account_id.in_(["acct_checking_01", "acct_savings_02", "acct_credit_03"]))
            )
            .all()
            if demo_item_ids
            else db.query(PlaidAccount)
            .filter(PlaidAccount.account_id.in_(["acct_checking_01", "acct_savings_02", "acct_credit_03"]))
            .all()
        )
        demo_acct_ids = [a.account_id for a in demo_accts]

        txns_deleted = (
            db.query(Transaction)
            .filter(
                (Transaction.transaction_id.like("plaid_txn_%"))
                | (Transaction.account_id.in_(demo_acct_ids) if demo_acct_ids else False)
            )
            .delete(synchronize_session=False)
        )
        accts_deleted = 0
        for a in demo_accts:
            db.delete(a)
            accts_deleted += 1
        items_deleted = 0
        for i in demo_items:
            db.delete(i)
            items_deleted += 1

        db.commit()
        return {
            "status": "purged_demo_data",
            "items_removed": items_deleted,
            "accounts_removed": accts_deleted,
            "transactions_removed": txns_deleted,
        }

    async def seed_sandbox_or_demo_data(
        self, db: Session, user_name: str = "System"
    ) -> Dict[str, Any]:
        """
        If PLAID_CLIENT_ID & PLAID_SECRET are configured and PLAID_ENV == 'sandbox',
        calls Plaid's /sandbox/public_token/create (ins_109508 First Platypus Bank) and
        syncs live Plaid Sandbox transactions.
        Otherwise, seeds realistic Plaid-shaped household accounts & transactions into SQLite
        (including several low-confidence / ambiguous transactions flagged needs_review=True).
        """
        if settings.plaid_configured and settings.plaid_env == "sandbox":
            sb_data = await self._plaid_post(
                "/sandbox/public_token/create",
                {
                    "institution_id": "ins_109508",
                    "initial_products": ["transactions"],
                },
            )
            exch = await self.exchange_public_token(
                db=db,
                public_token=sb_data["public_token"],
                institution_name="First Platypus Bank (Plaid Sandbox)",
                institution_id="ins_109508",
                user_name=user_name,
            )
            return {
                "mode": "plaid_sandbox_api",
                "institution_name": exch["institution_name"],
                "transactions_seeded": exch["sync_summary"]["added"],
            }

        # Deterministic local Plaid-shaped seed data
        demo_item = (
            db.query(PlaidItem)
            .filter(PlaidItem.item_id == "item_plaid_demo_household")
            .first()
        )
        if not demo_item:
            demo_item = PlaidItem(
                item_id="item_plaid_demo_household",
                institution_id="ins_demo_chase",
                institution_name="Chase & Fidelity Household (Local Plaid Seed)",
                access_token="demo-local-token-household",
                sync_cursor="cursor_demo_v1",
                created_by_name=user_name,
                last_synced_at=datetime.now(timezone.utc),
            )
            db.add(demo_item)

        demo_accounts = [
            {
                "account_id": "acct_checking_01",
                "name": "Joint Household Checking",
                "official_name": "Premier Plus Checking",
                "type": "depository",
                "subtype": "checking",
                "mask": "4412",
                "current_balance": 12450.80,
                "available_balance": 12450.80,
            },
            {
                "account_id": "acct_savings_02",
                "name": "High-Yield Emergency & Relocation Savings",
                "official_name": "High-Yield Savings",
                "type": "depository",
                "subtype": "savings",
                "mask": "8890",
                "current_balance": 42800.00,
                "available_balance": 42800.00,
            },
            {
                "account_id": "acct_credit_03",
                "name": "Household Rewards Visa",
                "official_name": "Sapphire Household Visa",
                "type": "credit",
                "subtype": "credit card",
                "mask": "9015",
                "current_balance": 1840.25,
                "available_balance": 18159.75,
            },
        ]

        acct_map: Dict[str, str] = {}
        for acct in demo_accounts:
            acct_map[acct["account_id"]] = acct["name"]
            existing_acct = (
                db.query(PlaidAccount)
                .filter(PlaidAccount.account_id == acct["account_id"])
                .first()
            )
            if not existing_acct:
                db.add(
                    PlaidAccount(
                        item_id="item_plaid_demo_household",
                        institution_name="Chase & Fidelity Household",
                        **acct,
                    )
                )

        demo_plaid_txns = [
            {
                "transaction_id": "plaid_txn_101",
                "account_id": "acct_checking_01",
                "date": "2026-11-01",
                "name": "DIRECT DEP PAYROLL EMPLOYER",
                "merchant_name": "Employer Payroll",
                "amount": -4925.00,
                "personal_finance_category": {
                    "primary": "INCOME",
                    "detailed": "INCOME_WAGES",
                    "confidence_level": "VERY_HIGH",
                },
            },
            {
                "transaction_id": "plaid_txn_102",
                "account_id": "acct_checking_01",
                "date": "2026-11-15",
                "name": "DIRECT DEP PAYROLL SPOUSE",
                "merchant_name": "Spouse Payroll",
                "amount": -4925.00,
                "personal_finance_category": {
                    "primary": "INCOME",
                    "detailed": "INCOME_WAGES",
                    "confidence_level": "VERY_HIGH",
                },
            },
            {
                "transaction_id": "plaid_txn_103",
                "account_id": "acct_checking_01",
                "date": "2026-11-02",
                "name": "ACH DEBIT MORTGAGE SERVICING",
                "merchant_name": "Home Loan Servicing",
                "amount": 2200.00,
                "personal_finance_category": {
                    "primary": "LOAN_PAYMENTS",
                    "detailed": "LOAN_PAYMENTS_MORTGAGE_PAYMENT",
                    "confidence_level": "VERY_HIGH",
                },
            },
            {
                "transaction_id": "plaid_txn_104",
                "account_id": "acct_credit_03",
                "date": "2026-11-23",
                "name": "H-E-B #412 BRYAN TX",
                "merchant_name": "H-E-B Grocery",
                "amount": 164.20,
                "personal_finance_category": {
                    "primary": "FOOD_AND_DRINK",
                    "detailed": "FOOD_AND_DRINK_GROCERIES",
                    "confidence_level": "VERY_HIGH",
                },
            },
            {
                "transaction_id": "plaid_txn_105",
                "account_id": "acct_credit_03",
                "date": "2026-11-10",
                "name": "WHOLE FOODS MARKET",
                "merchant_name": "Whole Foods Market",
                "amount": 631.20,
                "personal_finance_category": {
                    "primary": "FOOD_AND_DRINK",
                    "detailed": "FOOD_AND_DRINK_GROCERIES",
                    "confidence_level": "HIGH",
                },
            },
            {
                "transaction_id": "plaid_txn_106",
                "account_id": "acct_credit_03",
                "date": "2026-11-22",
                "name": "CAVA GRILL #108",
                "merchant_name": "Cava Grill",
                "amount": 42.60,
                "personal_finance_category": {
                    "primary": "FOOD_AND_DRINK",
                    "detailed": "FOOD_AND_DRINK_FAST_FOOD",
                    "confidence_level": "HIGH",
                },
            },
            {
                "transaction_id": "plaid_txn_107",
                "account_id": "acct_credit_03",
                "date": "2026-11-16",
                "name": "THE REPUBLIC STEAKHOUSE",
                "merchant_name": "The Republic Steakhouse",
                "amount": 321.80,
                "personal_finance_category": {
                    "primary": "FOOD_AND_DRINK",
                    "detailed": "FOOD_AND_DRINK_RESTAURANT",
                    "confidence_level": "HIGH",
                },
            },
            {
                "transaction_id": "plaid_txn_108",
                "account_id": "acct_credit_03",
                "date": "2026-11-21",
                "name": "U-HAUL MOVING SUPPLIES",
                "merchant_name": "U-Haul Moving Supplies",
                "amount": 185.00,
                "personal_finance_category": {
                    "primary": "GENERAL_MERCHANDISE",
                    "detailed": "GENERAL_MERCHANDISE_OTHER",
                    "confidence_level": "MEDIUM",
                },
            },
            {
                "transaction_id": "plaid_txn_109",
                "account_id": "acct_checking_01",
                "date": "2026-11-14",
                "name": "PODSTORAGE TRANSIT DEPOSIT",
                "merchant_name": "PodStorage Transit Deposit",
                "amount": 1240.00,
                "personal_finance_category": {
                    "primary": "GENERAL_SERVICES",
                    "detailed": "GENERAL_SERVICES_STORAGE",
                    "confidence_level": "MEDIUM",
                },
            },
            {
                "transaction_id": "plaid_txn_110",
                "account_id": "acct_credit_03",
                "date": "2026-11-19",
                "name": "TARGET T-2409 COLLEGE STATION",
                "merchant_name": "Target",
                "amount": 148.90,
                "personal_finance_category": {
                    "primary": "GENERAL_MERCHANDISE",
                    "detailed": "GENERAL_MERCHANDISE_SUPERSTORES",
                    "confidence_level": "MEDIUM",
                },
            },
            {
                "transaction_id": "plaid_txn_111",
                "account_id": "acct_credit_03",
                "date": "2026-11-12",
                "name": "AMZN MKTP US*94K12",
                "merchant_name": "Amazon Marketplace",
                "amount": 320.00,
                "personal_finance_category": {
                    "primary": "GENERAL_MERCHANDISE",
                    "detailed": "GENERAL_MERCHANDISE_ONLINE_MARKETPLACES",
                    "confidence_level": "LOW",
                },
            },
            {
                "transaction_id": "plaid_txn_112",
                "account_id": "acct_credit_03",
                "date": "2026-11-18",
                "name": "STREAMMAX PLUS MONTHLY",
                "merchant_name": "StreamMax Plus",
                "amount": 24.99,
                "personal_finance_category": {
                    "primary": "ENTERTAINMENT",
                    "detailed": "ENTERTAINMENT_TV_AND_MOVIES",
                    "confidence_level": "HIGH",
                },
            },
            {
                "transaction_id": "plaid_txn_113",
                "account_id": "acct_checking_01",
                "date": "2026-11-17",
                "name": "VENMO*PAYMENT 8831",
                "merchant_name": "Venmo Transfer",
                "amount": 178.40,
                "personal_finance_category": {
                    "primary": "GENERAL_SERVICES",
                    "detailed": "GENERAL_SERVICES_OTHER",
                    "confidence_level": "LOW",
                },
            },
            {
                "transaction_id": "plaid_txn_114",
                "account_id": "acct_credit_03",
                "date": "2026-11-05",
                "name": "BRYAN FITNESS CLUB MONTHLY",
                "merchant_name": "Bryan TX Gym Membership",
                "amount": 58.00,
                "personal_finance_category": {
                    "primary": "MEDICAL",
                    "detailed": "MEDICAL_GYMS_AND_FITNESS_CENTERS",
                    "confidence_level": "MEDIUM",
                },
            },
            {
                "transaction_id": "plaid_txn_115",
                "account_id": "acct_checking_01",
                "date": "2026-11-08",
                "name": "BTU ELECTRIC & FIBER INTERNET",
                "merchant_name": "City Utilities & Fiber",
                "amount": 318.50,
                "personal_finance_category": {
                    "primary": "RENT_AND_UTILITIES",
                    "detailed": "RENT_AND_UTILITIES_GAS_AND_ELECTRICITY",
                    "confidence_level": "HIGH",
                },
            },
            {
                "transaction_id": "plaid_txn_116",
                "account_id": "acct_credit_03",
                "date": "2026-11-11",
                "name": "SHELL OIL 5744219",
                "merchant_name": "Shell Gas Station",
                "amount": 215.10,
                "personal_finance_category": {
                    "primary": "TRANSPORTATION",
                    "detailed": "TRANSPORTATION_GAS",
                    "confidence_level": "HIGH",
                },
            },
        ]

        seeded_count = 0
        for raw_txn in demo_plaid_txns:
            existing = (
                db.query(Transaction)
                .filter(Transaction.transaction_id == raw_txn["transaction_id"])
                .first()
            )
            if not existing:
                self._upsert_plaid_transaction(db, raw_txn, acct_map)
                seeded_count += 1

        self._last_sync_at = datetime.now(timezone.utc)
        db.commit()
        return {
            "mode": "demo_local",
            "institution_name": "Chase & Fidelity Household (Local Plaid Seed)",
            "transactions_seeded": seeded_count,
        }

    def ensure_seeded(self, db: Session) -> None:
        """Only auto-seed sample transactions if AUTO_SEED_DEMO_DATA=true is explicitly enabled."""
        if not settings.auto_seed_demo_data:
            return
        if db.query(Transaction).count() == 0:
            import asyncio
            try:
                loop = asyncio.get_running_loop()
            except RuntimeError:
                loop = None

            if loop and loop.is_running():
                self._seed_local_demo_sync(db)
            else:
                asyncio.run(self.seed_sandbox_or_demo_data(db))

    def _seed_local_demo_sync(self, db: Session) -> None:
        """Synchronous helper to populate initial Plaid-shaped demo data if DB is empty."""
        import asyncio
        # Temporarily force local demo seed without network calls
        orig_id = settings.plaid_client_id
        try:
            settings.plaid_client_id = ""
            coro = self.seed_sandbox_or_demo_data(db)
            try:
                coro.send(None)
            except StopIteration:
                pass
        finally:
            settings.plaid_client_id = orig_id

    def update_transaction_category(
        self,
        db: Session,
        transaction_db_id: int,
        category: Optional[str],
        notes: Optional[str],
        needs_review: Optional[bool],
        create_rule_for_merchant: bool,
        user_name: str,
        source: str = "manual",
    ) -> Transaction:
        txn = db.query(Transaction).filter(Transaction.id == transaction_db_id).first()
        if not txn:
            raise ValueError(f"Transaction with ID {transaction_db_id} not found")

        if category is not None:
            cat_clean = category.strip()
            txn.category = cat_clean
            txn.category_source = source
            # Ensure the category exists in BudgetCategory table
            existing_cat = (
                db.query(BudgetCategory)
                .filter(BudgetCategory.name == cat_clean)
                .first()
            )
            if not existing_cat:
                db.add(
                    BudgetCategory(
                        name=cat_clean,
                        group_name="Flexible",
                        monthly_budget=0.0,
                    )
                )
            if needs_review is None:
                txn.needs_review = False

        if notes is not None:
            txn.notes = notes.strip()

        if needs_review is not None:
            txn.needs_review = needs_review

        txn.updated_by = user_name
        txn.updated_at = datetime.now(timezone.utc)

        if create_rule_for_merchant and category is not None and txn.merchant_name:
            self.upsert_merchant_rule(
                db=db,
                merchant_pattern=txn.merchant_name,
                category_name=category.strip(),
                user_name=user_name,
                apply_to_existing=True,
            )

        db.commit()
        db.refresh(txn)
        return txn

    def upsert_merchant_rule(
        self,
        db: Session,
        merchant_pattern: str,
        category_name: str,
        user_name: str,
        apply_to_existing: bool = True,
    ) -> Tuple[MerchantRule, int]:
        pattern_clean = merchant_pattern.strip()
        cat_clean = category_name.strip()

        existing_cat = (
            db.query(BudgetCategory)
            .filter(BudgetCategory.name == cat_clean)
            .first()
        )
        if not existing_cat:
            db.add(
                BudgetCategory(
                    name=cat_clean,
                    group_name="Flexible",
                    monthly_budget=0.0,
                )
            )

        rule = (
            db.query(MerchantRule)
            .filter(MerchantRule.merchant_pattern.ilike(pattern_clean))
            .first()
        )
        if rule:
            rule.merchant_pattern = pattern_clean
            rule.category_name = cat_clean
            rule.created_by_name = user_name
        else:
            rule = MerchantRule(
                merchant_pattern=pattern_clean,
                category_name=cat_clean,
                created_by_name=user_name,
            )
            db.add(rule)
        db.flush()

        updated_count = 0
        if apply_to_existing:
            pattern_lower = pattern_clean.lower()
            all_txns = db.query(Transaction).all()
            for t in all_txns:
                haystack = f"{t.merchant_name} {t.name}".lower()
                if pattern_lower in haystack:
                    t.category = cat_clean
                    t.category_source = "rule"
                    t.needs_review = False
                    t.updated_by = user_name
                    updated_count += 1

        db.commit()
        db.refresh(rule)
        return rule, updated_count

    def compute_cashflow_and_budgets(
        self, db: Session, month_prefix: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Calculate monthly income, expenses (with and without one-off relocation expenses),
        savings rate, and per-category budget progress from local Plaid transactions.
        """
        self.ensure_seeded(db)
        txns = db.query(Transaction).order_by(Transaction.date.desc()).all()
        if not month_prefix:
            if txns:
                month_prefix = txns[0].date[:7]
            else:
                month_prefix = datetime.now(timezone.utc).strftime("%Y-%m")

        month_txns = [t for t in txns if t.date.startswith(month_prefix)]
        categories = (
            db.query(BudgetCategory)
            .order_by(BudgetCategory.group_name.asc(), BudgetCategory.name.asc())
            .all()
        )
        cat_meta: Dict[str, BudgetCategory] = {c.name: c for c in categories}

        total_income = 0.0
        total_expenses_inc_moving = 0.0
        total_expenses_exc_moving = 0.0
        spend_by_category: Dict[str, float] = {c.name: 0.0 for c in categories}
        count_by_category: Dict[str, int] = {c.name: 0 for c in categories}

        for t in month_txns:
            c_obj = cat_meta.get(t.category)
            if c_obj and c_obj.is_transfer:
                continue

            if t.amount < 0 or (c_obj and c_obj.is_income):
                total_income += abs(t.amount)
                if t.category in spend_by_category:
                    spend_by_category[t.category] += abs(t.amount)
                    count_by_category[t.category] += 1
            else:
                total_expenses_inc_moving += t.amount
                if "moving" not in t.category.lower() and "relocation" not in t.category.lower():
                    total_expenses_exc_moving += t.amount
                spend_by_category[t.category] = (
                    spend_by_category.get(t.category, 0.0) + t.amount
                )
                count_by_category[t.category] = (
                    count_by_category.get(t.category, 0) + 1
                )

        net_inc = round(total_income - total_expenses_inc_moving, 2)
        net_exc = round(total_income - total_expenses_exc_moving, 2)
        rate_inc = (
            round((net_inc / total_income) * 100.0, 1) if total_income > 0 else 0.0
        )
        rate_exc = (
            round((net_exc / total_income) * 100.0, 1) if total_income > 0 else 0.0
        )

        category_rows: List[Dict[str, Any]] = []
        for c in categories:
            if c.is_income or c.is_transfer:
                continue
            actual = round(spend_by_category.get(c.name, 0.0), 2)
            budgeted = round(c.monthly_budget, 2)
            remaining = round(budgeted - actual, 2)
            util_pct = (
                round((actual / budgeted) * 100.0, 1)
                if budgeted > 0
                else (100.0 if actual > 0 else 0.0)
            )
            category_rows.append(
                {
                    "category": c.name,
                    "group": c.group_name,
                    "budgeted": budgeted,
                    "actual": actual,
                    "remaining": remaining,
                    "utilization_pct": util_pct,
                    "transaction_count": count_by_category.get(c.name, 0),
                }
            )

        needs_review_count = sum(1 for t in txns if t.needs_review)

        return {
            "month": month_prefix,
            "days_elapsed_pct": 80.0,
            "total_income": round(total_income, 2),
            "total_expenses_including_moving": round(total_expenses_inc_moving, 2),
            "total_expenses_excluding_moving": round(total_expenses_exc_moving, 2),
            "net_savings_including_moving": net_inc,
            "net_savings_excluding_moving": net_exc,
            "savings_rate_including_moving_pct": rate_inc,
            "savings_rate_excluding_moving_pct": rate_exc,
            "needs_review_count": needs_review_count,
            "total_transactions_count": len(txns),
            "categories": category_rows,
        }


plaid_service = PlaidService()
