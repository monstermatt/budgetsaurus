import asyncio
import csv
import io
import json
import logging
import secrets
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from typing import Any, AsyncGenerator, Dict, List, Optional, Tuple

logger = logging.getLogger(__name__)

from fastapi import Body, Depends, FastAPI, Header, HTTPException, Query, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import Response
from sqlalchemy.orm import Session

from app.config import settings
from app.database import (
    BudgetCategory,
    HouseholdSetting,
    MerchantRule,
    Message,
    PinnedItem,
    PlaidAccount,
    PlaidItem,
    SessionLocal,
    Thread,
    Transaction,
    get_db,
    init_db,
)
from app.gemini_service import GeminiServiceError, gemini_analyst
from app.plaid_service import plaid_service
from app.schemas import (
    BudgetCategoryCreateRequest,
    BudgetCategoryResponse,
    BudgetCategoryUpdateRequest,
    CashflowAndBudgetSummaryResponse,
    ChatRequest,
    ChatTurnResponse,
    HouseholdSettingResponse,
    HouseholdSettingUpdate,
    MerchantRuleCreateRequest,
    MerchantRuleResponse,
    MessageResponse,
    PinnedItemCreateRequest,
    PinnedItemResponse,
    PinnedItemUpdateRequest,
    PlaidAccountResponse,
    PlaidExchangeTokenRequest,
    PlaidItemResponse,
    PlaidLinkTokenRequest,
    PlaidLinkTokenResponse,
    PresetButtonSchema,
    ThreadCreateRequest,
    ThreadDetailResponse,
    ThreadSummaryResponse,
    TransactionResponse,
    TransactionUpdateRequest,
)


async def _periodic_plaid_sync_loop(interval_hours: float) -> None:
    """Background loop that syncs live Plaid items every `interval_hours` hours."""
    interval_seconds = max(300.0, interval_hours * 3600.0)
    while True:
        try:
            await asyncio.sleep(interval_seconds)
            if not settings.plaid_configured:
                continue
            with SessionLocal() as db:
                live_items = (
                    db.query(PlaidItem)
                    .filter(~PlaidItem.access_token.like("demo-local-token%"))
                    .count()
                )
                if live_items > 0:
                    res = await plaid_service.sync_all_items(db)
                    logger.info(
                        "Scheduled Plaid sync finished: synced=%s failed=%s added=%s modified=%s",
                        res.get("items_synced"),
                        res.get("items_failed"),
                        res.get("added"),
                        res.get("modified"),
                    )
        except asyncio.CancelledError:
            break
        except Exception as exc:
            logger.warning("Scheduled Plaid sync loop error: %s", exc)


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncGenerator[None, None]:
    init_db()
    with SessionLocal() as db:
        plaid_service.ensure_seeded(db)
    bg_task: Optional[asyncio.Task[None]] = None
    if settings.plaid_sync_interval_hours > 0:
        bg_task = asyncio.create_task(
            _periodic_plaid_sync_loop(settings.plaid_sync_interval_hours)
        )
    try:
        yield
    finally:
        if bg_task:
            bg_task.cancel()
            try:
                await bg_task
            except asyncio.CancelledError:
                pass


app = FastAPI(
    title="Plaid + Gemini Household Budget & Categorization Analyst API",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


def get_verified_household_user(
    x_user_email: str = Header(default="", alias="X-User-Email"),
    x_user_name: str = Header(default="", alias="X-User-Name"),
    x_api_secret: str = Header(default="", alias="X-API-Secret"),
) -> Tuple[str, str]:
    """
    1. If SHARED_API_SECRET is configured to a real secret, verify the X-API-Secret header
       sent by the Next.js server-side proxy using constant-time comparison.
    2. Verify that the caller's email is in the 2-person household allowlist
       (or allow fallback demo user when NEXT_PUBLIC_DEV_BYPASS_AUTH=true).
    """
    if settings.enforce_shared_secret:
        if not x_api_secret or not secrets.compare_digest(
            x_api_secret.strip(), settings.shared_api_secret
        ):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Unauthorized: Invalid or missing X-API-Secret header.",
            )

    email = x_user_email.strip().lower()
    name = x_user_name.strip() or (email.split("@")[0].title() if email else "Household Partner")

    if not email and settings.dev_bypass_auth:
        default_email = settings.allowed_emails[0] if settings.allowed_emails else "matt@matthewgurrola.com"
        return default_email, name

    if not email or email not in settings.allowed_emails:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access denied: Your email is not on the household allowlist.",
        )
    return email, name


def _serialize_message(msg: Message) -> MessageResponse:
    try:
        tools = json.loads(msg.tool_calls_json or "[]")
    except json.JSONDecodeError:
        tools = []
    return MessageResponse(
        id=msg.id,
        thread_id=msg.thread_id,
        role=msg.role,
        author_name=msg.author_name,
        author_email=msg.author_email,
        content_markdown=msg.content_markdown,
        tool_calls=tools,
        created_at=msg.created_at,
    )


def _serialize_transaction(t: Transaction) -> TransactionResponse:
    return TransactionResponse(
        id=t.id,
        transaction_id=t.transaction_id,
        account_id=t.account_id,
        account_name=t.account_name,
        date=t.date,
        name=t.name,
        merchant_name=t.merchant_name,
        amount=t.amount,
        iso_currency_code=t.iso_currency_code,
        pending=t.pending,
        plaid_primary_category=t.plaid_primary_category,
        plaid_detailed_category=t.plaid_detailed_category,
        plaid_confidence=t.plaid_confidence,
        category=t.category,
        category_source=t.category_source,
        needs_review=t.needs_review,
        notes=t.notes,
        updated_by=t.updated_by,
        updated_at=t.updated_at,
    )


@app.get("/api/health")
def health_check(db: Session = Depends(get_db)) -> Dict[str, Any]:
    plaid_service.ensure_seeded(db)
    return {
        "status": "ok",
        "plaid": plaid_service.get_sync_status(db),
        "allowed_emails_count": len(settings.allowed_emails),
        "shared_secret_enforced": settings.enforce_shared_secret,
    }


# ==============================================================================
# Household Context & Preset Buttons
# ==============================================================================
@app.get("/api/settings", response_model=HouseholdSettingResponse)
def get_household_settings(
    user: Tuple[str, str] = Depends(get_verified_household_user),
    db: Session = Depends(get_db),
) -> HouseholdSettingResponse:
    setting = db.query(HouseholdSetting).first()
    presets_raw = json.loads(setting.presets_json) if setting else []
    return HouseholdSettingResponse(
        context_prompt=setting.context_prompt,
        presets=[PresetButtonSchema(**p) for p in presets_raw],
        updated_by=setting.updated_by,
        updated_at=setting.updated_at,
    )


@app.put("/api/settings", response_model=HouseholdSettingResponse)
def update_household_settings(
    payload: HouseholdSettingUpdate,
    user: Tuple[str, str] = Depends(get_verified_household_user),
    db: Session = Depends(get_db),
) -> HouseholdSettingResponse:
    _, user_name = user
    setting = db.query(HouseholdSetting).first()
    setting.context_prompt = payload.context_prompt
    setting.presets_json = json.dumps([p.model_dump() for p in payload.presets])
    setting.updated_by = user_name
    setting.updated_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(setting)
    return HouseholdSettingResponse(
        context_prompt=setting.context_prompt,
        presets=payload.presets,
        updated_by=setting.updated_by,
        updated_at=setting.updated_at,
    )


# ==============================================================================
# Plaid Link, Sandbox Seed, Connected Bank Management & Sync
# ==============================================================================
@app.post("/api/plaid/link-token", response_model=PlaidLinkTokenResponse)
async def create_plaid_link_token(
    payload: Optional[PlaidLinkTokenRequest] = Body(default=None),
    user: Tuple[str, str] = Depends(get_verified_household_user),
    db: Session = Depends(get_db),
) -> PlaidLinkTokenResponse:
    user_email, user_name = user
    try:
        res = await plaid_service.create_link_token(
            user_email=user_email,
            user_name=user_name,
            db=db,
            item_db_id=payload.item_db_id if payload else None,
        )
        return PlaidLinkTokenResponse(**res)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/api/plaid/exchange-token")
async def exchange_plaid_public_token(
    payload: PlaidExchangeTokenRequest,
    user: Tuple[str, str] = Depends(get_verified_household_user),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    _, user_name = user
    try:
        return await plaid_service.exchange_public_token(
            db=db,
            public_token=payload.public_token,
            institution_name=payload.institution_name or "Linked Bank",
            institution_id=payload.institution_id,
            user_name=user_name,
        )
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/api/plaid/sync")
async def sync_plaid_transactions(
    user: Tuple[str, str] = Depends(get_verified_household_user),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    try:
        return await plaid_service.sync_all_items(db)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/api/plaid/seed-sandbox")
async def seed_plaid_sandbox(
    user: Tuple[str, str] = Depends(get_verified_household_user),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    _, user_name = user
    try:
        return await plaid_service.seed_sandbox_or_demo_data(db=db, user_name=user_name)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/api/plaid/purge-demo")
def purge_demo_plaid_data(
    user: Tuple[str, str] = Depends(get_verified_household_user),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    return plaid_service.purge_demo_data(db)


@app.get("/api/plaid/status")
def get_plaid_status(
    user: Tuple[str, str] = Depends(get_verified_household_user),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    return plaid_service.get_sync_status(db)


@app.post("/api/plaid/items/{item_db_id}/sync")
async def sync_single_plaid_item(
    item_db_id: int,
    user: Tuple[str, str] = Depends(get_verified_household_user),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    try:
        return await plaid_service.sync_single_item_by_id(db, item_db_id=item_db_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.get("/api/plaid/items", response_model=List[PlaidItemResponse])
def list_plaid_items(
    user: Tuple[str, str] = Depends(get_verified_household_user),
    db: Session = Depends(get_db),
) -> List[PlaidItemResponse]:
    plaid_service.ensure_seeded(db)
    items = db.query(PlaidItem).order_by(PlaidItem.created_at.desc()).all()
    results: List[PlaidItemResponse] = []
    for i in items:
        accts = db.query(PlaidAccount).filter(PlaidAccount.item_id == i.item_id).all()
        acct_ids = [a.account_id for a in accts]
        txn_count = (
            db.query(Transaction).filter(Transaction.account_id.in_(acct_ids)).count()
            if acct_ids
            else 0
        )
        results.append(
            PlaidItemResponse(
                id=i.id,
                item_id=i.item_id,
                institution_id=i.institution_id,
                institution_name=i.institution_name,
                is_demo=i.access_token.startswith("demo-local-token"),
                needs_reauth=bool(i.needs_reauth),
                last_error=i.last_error,
                account_count=len(accts),
                transaction_count=txn_count,
                last_synced_at=i.last_synced_at,
                created_by_name=i.created_by_name,
                created_at=i.created_at,
            )
        )
    return results


@app.delete("/api/plaid/items/{item_db_id}")
async def delete_plaid_item(
    item_db_id: int,
    user: Tuple[str, str] = Depends(get_verified_household_user),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    try:
        return await plaid_service.remove_plaid_item(db, item_db_id=item_db_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@app.get("/api/plaid/accounts", response_model=List[PlaidAccountResponse])
def list_plaid_accounts(
    user: Tuple[str, str] = Depends(get_verified_household_user),
    db: Session = Depends(get_db),
) -> List[PlaidAccountResponse]:
    plaid_service.ensure_seeded(db)
    accounts = db.query(PlaidAccount).order_by(PlaidAccount.id.asc()).all()
    return [
        PlaidAccountResponse(
            id=a.id,
            account_id=a.account_id,
            item_id=a.item_id,
            institution_name=a.institution_name,
            name=a.name,
            official_name=a.official_name,
            type=a.type,
            subtype=a.subtype,
            mask=a.mask,
            current_balance=a.current_balance,
            available_balance=a.available_balance,
            iso_currency_code=a.iso_currency_code,
            updated_at=a.updated_at,
        )
        for a in accounts
    ]


# ==============================================================================
# Local Transactions, Categorization, Rules & Monthly Cashflow/Budgets
# ==============================================================================
@app.get("/api/transactions", response_model=List[TransactionResponse])
def list_transactions(
    category: Optional[str] = Query(default=None),
    needs_review: Optional[bool] = Query(default=None),
    search: Optional[str] = Query(default=None),
    limit: int = Query(default=200, ge=1, le=1000),
    user: Tuple[str, str] = Depends(get_verified_household_user),
    db: Session = Depends(get_db),
) -> List[TransactionResponse]:
    plaid_service.ensure_seeded(db)
    query = db.query(Transaction).order_by(Transaction.date.desc(), Transaction.id.desc())
    if needs_review is not None:
        query = query.filter(Transaction.needs_review.is_(needs_review))
    if category:
        query = query.filter(Transaction.category == category)

    txns = query.all()
    if search:
        s_lower = search.strip().lower()
        txns = [
            t
            for t in txns
            if s_lower in t.merchant_name.lower()
            or s_lower in t.name.lower()
            or s_lower in t.category.lower()
            or s_lower in (t.notes or "").lower()
        ]
    return [_serialize_transaction(t) for t in txns[:limit]]


@app.patch("/api/transactions/{transaction_db_id}", response_model=TransactionResponse)
def update_transaction(
    transaction_db_id: int,
    payload: TransactionUpdateRequest,
    user: Tuple[str, str] = Depends(get_verified_household_user),
    db: Session = Depends(get_db),
) -> TransactionResponse:
    _, user_name = user
    try:
        updated = plaid_service.update_transaction_category(
            db=db,
            transaction_db_id=transaction_db_id,
            category=payload.category,
            notes=payload.notes,
            needs_review=payload.needs_review,
            create_rule_for_merchant=payload.create_rule_for_merchant,
            user_name=user_name,
            source="manual",
        )
        return _serialize_transaction(updated)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@app.get("/api/categories", response_model=List[BudgetCategoryResponse])
def list_categories(
    user: Tuple[str, str] = Depends(get_verified_household_user),
    db: Session = Depends(get_db),
) -> List[BudgetCategoryResponse]:
    cats = (
        db.query(BudgetCategory)
        .order_by(BudgetCategory.group_name.asc(), BudgetCategory.name.asc())
        .all()
    )
    return [
        BudgetCategoryResponse(
            id=c.id,
            name=c.name,
            group_name=c.group_name,
            monthly_budget=c.monthly_budget,
            is_income=c.is_income,
            is_transfer=c.is_transfer,
        )
        for c in cats
    ]


@app.post("/api/categories", response_model=BudgetCategoryResponse, status_code=status.HTTP_201_CREATED)
def create_category(
    payload: BudgetCategoryCreateRequest,
    user: Tuple[str, str] = Depends(get_verified_household_user),
    db: Session = Depends(get_db),
) -> BudgetCategoryResponse:
    name_clean = payload.name.strip()
    existing = db.query(BudgetCategory).filter(BudgetCategory.name.ilike(name_clean)).first()
    if existing:
        raise HTTPException(status_code=400, detail=f"Category '{name_clean}' already exists.")
    cat = BudgetCategory(
        name=name_clean,
        group_name=payload.group_name.strip() or "Flexible",
        monthly_budget=payload.monthly_budget,
        is_income=payload.is_income,
        is_transfer=payload.is_transfer,
    )
    db.add(cat)
    db.commit()
    db.refresh(cat)
    return BudgetCategoryResponse(
        id=cat.id,
        name=cat.name,
        group_name=cat.group_name,
        monthly_budget=cat.monthly_budget,
        is_income=cat.is_income,
        is_transfer=cat.is_transfer,
    )


@app.patch("/api/categories/{category_id}", response_model=BudgetCategoryResponse)
def update_category_budget(
    category_id: int,
    payload: BudgetCategoryUpdateRequest,
    user: Tuple[str, str] = Depends(get_verified_household_user),
    db: Session = Depends(get_db),
) -> BudgetCategoryResponse:
    cat = db.query(BudgetCategory).filter(BudgetCategory.id == category_id).first()
    if not cat:
        raise HTTPException(status_code=404, detail="Category not found")
    if payload.monthly_budget is not None:
        cat.monthly_budget = payload.monthly_budget
    if payload.group_name is not None:
        cat.group_name = payload.group_name.strip()
    db.commit()
    db.refresh(cat)
    return BudgetCategoryResponse(
        id=cat.id,
        name=cat.name,
        group_name=cat.group_name,
        monthly_budget=cat.monthly_budget,
        is_income=cat.is_income,
        is_transfer=cat.is_transfer,
    )


@app.get("/api/rules", response_model=List[MerchantRuleResponse])
def list_merchant_rules(
    user: Tuple[str, str] = Depends(get_verified_household_user),
    db: Session = Depends(get_db),
) -> List[MerchantRuleResponse]:
    rules = db.query(MerchantRule).order_by(MerchantRule.id.desc()).all()
    return [
        MerchantRuleResponse(
            id=r.id,
            merchant_pattern=r.merchant_pattern,
            category_name=r.category_name,
            created_by_name=r.created_by_name,
            created_at=r.created_at,
        )
        for r in rules
    ]


@app.post("/api/rules", response_model=MerchantRuleResponse, status_code=status.HTTP_201_CREATED)
def create_merchant_rule(
    payload: MerchantRuleCreateRequest,
    user: Tuple[str, str] = Depends(get_verified_household_user),
    db: Session = Depends(get_db),
) -> MerchantRuleResponse:
    _, user_name = user
    rule, _ = plaid_service.upsert_merchant_rule(
        db=db,
        merchant_pattern=payload.merchant_pattern,
        category_name=payload.category_name,
        user_name=user_name,
        apply_to_existing=payload.apply_to_existing,
    )
    return MerchantRuleResponse(
        id=rule.id,
        merchant_pattern=rule.merchant_pattern,
        category_name=rule.category_name,
        created_by_name=rule.created_by_name,
        created_at=rule.created_at,
    )


@app.delete("/api/rules/{rule_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_merchant_rule(
    rule_id: int,
    user: Tuple[str, str] = Depends(get_verified_household_user),
    db: Session = Depends(get_db),
) -> None:
    rule = db.query(MerchantRule).filter(MerchantRule.id == rule_id).first()
    if not rule:
        raise HTTPException(status_code=404, detail="Rule not found")
    db.delete(rule)
    db.commit()


@app.get("/api/cashflow", response_model=CashflowAndBudgetSummaryResponse)
def get_cashflow_and_budgets(
    month: Optional[str] = Query(default=None),
    user: Tuple[str, str] = Depends(get_verified_household_user),
    db: Session = Depends(get_db),
) -> CashflowAndBudgetSummaryResponse:
    summary = plaid_service.compute_cashflow_and_budgets(db, month_prefix=month)
    return CashflowAndBudgetSummaryResponse(**summary)


# ==============================================================================
# Database Backup & CSV Export (EC2 Persistence Helpers)
# ==============================================================================
@app.get("/api/export/backup")
def export_household_backup(
    user: Tuple[str, str] = Depends(get_verified_household_user),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    """Export all household settings, categories, rules, accounts, transactions, threads, and pins as JSON."""
    setting = db.query(HouseholdSetting).first()
    categories = db.query(BudgetCategory).order_by(BudgetCategory.id.asc()).all()
    rules = db.query(MerchantRule).order_by(MerchantRule.id.asc()).all()
    items = db.query(PlaidItem).order_by(PlaidItem.id.asc()).all()
    accounts = db.query(PlaidAccount).order_by(PlaidAccount.id.asc()).all()
    transactions = db.query(Transaction).order_by(Transaction.date.desc()).all()
    pins = db.query(PinnedItem).order_by(PinnedItem.id.asc()).all()

    return {
        "exported_at": datetime.now(timezone.utc).isoformat(),
        "household_context": setting.context_prompt if setting else "",
        "categories": [
            {
                "name": c.name,
                "group_name": c.group_name,
                "monthly_budget": c.monthly_budget,
                "is_income": c.is_income,
                "is_transfer": c.is_transfer,
            }
            for c in categories
        ],
        "merchant_rules": [
            {
                "merchant_pattern": r.merchant_pattern,
                "category_name": r.category_name,
                "created_by_name": r.created_by_name,
            }
            for r in rules
        ],
        "linked_institutions": [
            {
                "item_id": i.item_id,
                "institution_name": i.institution_name,
                "last_synced_at": i.last_synced_at.isoformat() if i.last_synced_at else None,
            }
            for i in items
        ],
        "accounts": [
            {
                "account_id": a.account_id,
                "name": a.name,
                "institution_name": a.institution_name,
                "type": a.type,
                "subtype": a.subtype,
                "mask": a.mask,
                "current_balance": a.current_balance,
            }
            for a in accounts
        ],
        "transactions": [
            _serialize_transaction(t).model_dump(mode="json") for t in transactions
        ],
        "pinned_items": [
            {
                "title": p.title,
                "notes": p.notes,
                "status": p.status,
                "created_by_name": p.created_by_name,
                "completed_by_name": p.completed_by_name,
            }
            for p in pins
        ],
    }


@app.get("/api/export/transactions.csv")
def export_transactions_csv(
    user: Tuple[str, str] = Depends(get_verified_household_user),
    db: Session = Depends(get_db),
) -> Response:
    """Export all local Plaid transactions and their assigned household categories as a CSV file."""
    txns = db.query(Transaction).order_by(Transaction.date.desc(), Transaction.id.desc()).all()
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(
        [
            "date",
            "merchant_name",
            "description",
            "account_name",
            "amount",
            "category",
            "category_source",
            "needs_review",
            "plaid_primary_category",
            "plaid_confidence",
            "notes",
        ]
    )
    for t in txns:
        writer.writerow(
            [
                t.date,
                t.merchant_name,
                t.name,
                t.account_name,
                f"{t.amount:.2f}",
                t.category,
                t.category_source,
                t.needs_review,
                t.plaid_primary_category,
                t.plaid_confidence,
                t.notes,
            ]
        )
    return Response(
        content=buf.getvalue(),
        media_type="text/csv",
        headers={
            "Content-Disposition": 'attachment; filename="household_transactions.csv"'
        },
    )


# ==============================================================================
# Shared Check-In Threads & Gemini Chat
# ==============================================================================
@app.get("/api/threads", response_model=List[ThreadSummaryResponse])
def list_threads(
    user: Tuple[str, str] = Depends(get_verified_household_user),
    db: Session = Depends(get_db),
) -> List[ThreadSummaryResponse]:
    threads = db.query(Thread).order_by(Thread.updated_at.desc()).all()
    return [
        ThreadSummaryResponse(
            id=t.id,
            title=t.title,
            created_by_email=t.created_by_email,
            created_by_name=t.created_by_name,
            created_at=t.created_at,
            updated_at=t.updated_at,
            message_count=len(t.messages),
        )
        for t in threads
    ]


@app.post("/api/threads", response_model=ThreadDetailResponse, status_code=status.HTTP_201_CREATED)
def create_thread(
    payload: ThreadCreateRequest,
    user: Tuple[str, str] = Depends(get_verified_household_user),
    db: Session = Depends(get_db),
) -> ThreadDetailResponse:
    user_email, user_name = user
    thread = Thread(
        title=payload.title.strip(),
        created_by_email=user_email,
        created_by_name=user_name,
    )
    db.add(thread)
    db.commit()
    db.refresh(thread)
    return ThreadDetailResponse(
        id=thread.id,
        title=thread.title,
        created_by_email=thread.created_by_email,
        created_by_name=thread.created_by_name,
        created_at=thread.created_at,
        updated_at=thread.updated_at,
        messages=[],
    )


@app.get("/api/threads/{thread_id}", response_model=ThreadDetailResponse)
def get_thread(
    thread_id: int,
    user: Tuple[str, str] = Depends(get_verified_household_user),
    db: Session = Depends(get_db),
) -> ThreadDetailResponse:
    thread = db.query(Thread).filter(Thread.id == thread_id).first()
    if not thread:
        raise HTTPException(status_code=404, detail="Thread not found")
    return ThreadDetailResponse(
        id=thread.id,
        title=thread.title,
        created_by_email=thread.created_by_email,
        created_by_name=thread.created_by_name,
        created_at=thread.created_at,
        updated_at=thread.updated_at,
        messages=[_serialize_message(m) for m in thread.messages],
    )


@app.delete("/api/threads/{thread_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_thread(
    thread_id: int,
    user: Tuple[str, str] = Depends(get_verified_household_user),
    db: Session = Depends(get_db),
) -> None:
    thread = db.query(Thread).filter(Thread.id == thread_id).first()
    if not thread:
        raise HTTPException(status_code=404, detail="Thread not found")
    db.delete(thread)
    db.commit()


@app.post("/api/threads/{thread_id}/messages", response_model=ChatTurnResponse)
async def post_message_to_thread(
    thread_id: int,
    payload: ChatRequest,
    user: Tuple[str, str] = Depends(get_verified_household_user),
    db: Session = Depends(get_db),
) -> ChatTurnResponse:
    user_email, user_name = user
    thread = db.query(Thread).filter(Thread.id == thread_id).first()
    if not thread:
        raise HTTPException(status_code=404, detail="Thread not found")

    setting = db.query(HouseholdSetting).first()
    household_context = setting.context_prompt if setting else ""

    history = [
        {
            "role": m.role,
            "author_name": m.author_name,
            "content": m.content_markdown,
        }
        for m in thread.messages
    ]

    prompt_text = payload.prompt.strip()
    try:
        reply_markdown, invoked_tools = await gemini_analyst.generate_analysis(
            prompt=prompt_text,
            household_context=household_context,
            thread_history=history,
            current_user_name=user_name,
            db=db,
        )
    except GeminiServiceError as exc:
        db.rollback()
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc
    except Exception as exc:
        db.rollback()
        logger.exception("Unexpected error while handling chat message in thread %s", thread.id)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Unexpected error while generating Gemini analysis. Check backend logs for details.",
        ) from exc

    user_msg = Message(
        thread_id=thread.id,
        role="user",
        author_name=user_name,
        author_email=user_email,
        content_markdown=prompt_text,
        tool_calls_json="[]",
    )
    assistant_msg = Message(
        thread_id=thread.id,
        role="assistant",
        author_name="Gemini Budget Analyst",
        author_email="gemini@household.local",
        content_markdown=reply_markdown,
        tool_calls_json=json.dumps(invoked_tools),
    )
    db.add(user_msg)
    db.add(assistant_msg)
    thread.updated_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(user_msg)
    db.refresh(assistant_msg)

    return ChatTurnResponse(
        user_message=_serialize_message(user_msg),
        assistant_message=_serialize_message(assistant_msg),
        sync_status=plaid_service.get_sync_status(db),
    )


# ==============================================================================
# Shared Pinned Household Action Board
# ==============================================================================
@app.get("/api/pins", response_model=List[PinnedItemResponse])
def list_pinned_items(
    user: Tuple[str, str] = Depends(get_verified_household_user),
    db: Session = Depends(get_db),
) -> List[PinnedItemResponse]:
    pins = db.query(PinnedItem).order_by(PinnedItem.status.desc(), PinnedItem.created_at.desc()).all()
    return [
        PinnedItemResponse(
            id=p.id,
            source_message_id=p.source_message_id,
            title=p.title,
            notes=p.notes,
            status=p.status,
            created_by_name=p.created_by_name,
            completed_by_name=p.completed_by_name,
            created_at=p.created_at,
        )
        for p in pins
    ]


@app.post("/api/pins", response_model=PinnedItemResponse, status_code=status.HTTP_201_CREATED)
def create_pinned_item(
    payload: PinnedItemCreateRequest,
    user: Tuple[str, str] = Depends(get_verified_household_user),
    db: Session = Depends(get_db),
) -> PinnedItemResponse:
    _, user_name = user
    pin = PinnedItem(
        source_message_id=payload.source_message_id,
        title=payload.title.strip(),
        notes=payload.notes.strip(),
        status="open",
        created_by_name=user_name,
    )
    db.add(pin)
    db.commit()
    db.refresh(pin)
    return PinnedItemResponse(
        id=pin.id,
        source_message_id=pin.source_message_id,
        title=pin.title,
        notes=pin.notes,
        status=pin.status,
        created_by_name=pin.created_by_name,
        completed_by_name=pin.completed_by_name,
        created_at=pin.created_at,
    )


@app.patch("/api/pins/{pin_id}", response_model=PinnedItemResponse)
def update_pinned_item(
    pin_id: int,
    payload: PinnedItemUpdateRequest,
    user: Tuple[str, str] = Depends(get_verified_household_user),
    db: Session = Depends(get_db),
) -> PinnedItemResponse:
    _, user_name = user
    pin = db.query(PinnedItem).filter(PinnedItem.id == pin_id).first()
    if not pin:
        raise HTTPException(status_code=404, detail="Pinned item not found")

    if payload.title is not None:
        pin.title = payload.title.strip()
    if payload.notes is not None:
        pin.notes = payload.notes.strip()
    if payload.status is not None:
        pin.status = payload.status
        pin.completed_by_name = user_name if payload.status == "done" else None

    db.commit()
    db.refresh(pin)
    return PinnedItemResponse(
        id=pin.id,
        source_message_id=pin.source_message_id,
        title=pin.title,
        notes=pin.notes,
        status=pin.status,
        created_by_name=pin.created_by_name,
        completed_by_name=pin.completed_by_name,
        created_at=pin.created_at,
    )


@app.delete("/api/pins/{pin_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_pinned_item(
    pin_id: int,
    user: Tuple[str, str] = Depends(get_verified_household_user),
    db: Session = Depends(get_db),
) -> None:
    pin = db.query(PinnedItem).filter(PinnedItem.id == pin_id).first()
    if not pin:
        raise HTTPException(status_code=404, detail="Pinned item not found")
    db.delete(pin)
    db.commit()
