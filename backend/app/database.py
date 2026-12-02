import json
import os
from datetime import datetime, timezone
from typing import Generator

from sqlalchemy import (
    Boolean,
    Column,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    create_engine,
    event,
    text,
)
from sqlalchemy.orm import DeclarativeBase, Session, relationship, sessionmaker

from app.config import settings


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


if settings.database_url.startswith("sqlite:///"):
    sqlite_path = settings.database_url.replace("sqlite:///", "", 1)
    parent_dir = os.path.dirname(sqlite_path)
    if parent_dir:
        os.makedirs(parent_dir, exist_ok=True)
    engine = create_engine(
        settings.database_url,
        connect_args={"check_same_thread": False, "timeout": 30},
    )

    @event.listens_for(engine, "connect")
    def _set_sqlite_wal_pragma(dbapi_connection, _connection_record) -> None:  # type: ignore[no-untyped-def]
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA journal_mode=WAL;")
        cursor.execute("PRAGMA synchronous=NORMAL;")
        cursor.execute("PRAGMA foreign_keys=ON;")
        cursor.close()
else:
    engine = create_engine(settings.database_url)

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


class Base(DeclarativeBase):
    pass


DEFAULT_HOUSEHOLD_CONTEXT = (
    "We are doing collaborative household budgetary analysis using bank transactions synced directly via Plaid. "
    "Prioritize accurate transaction categorization and merchant rules, exclude one-time Boston relocation and moving expenses "
    "from our normal monthly discretionary run-rate, and highlight actionable ways to hit our monthly savings target."
)

DEFAULT_PRESETS = [
    {
        "id": "triage_categories",
        "label": "Triage Needs-Review Transactions",
        "description": "Inspect low-confidence or ambiguous Plaid transactions and categorize them or create rules.",
        "prompt": (
            "Fetch all transactions currently flagged as 'needs_review', propose the best household category "
            "for each one based on merchant and amount, categorize the clear ones, and suggest any merchant rules "
            "we should save."
        ),
    },
    {
        "id": "weekly_pace",
        "label": "Weekly Pace & Budget Check",
        "description": "Compare month-to-date Plaid spending pace against our category budgets.",
        "prompt": (
            "Run a Month-to-Date Weekly Pace Check: fetch our current month category budgets and monthly cashflow, "
            "compare our spending percentage against how far through the month we are, and highlight "
            "any discretionary categories pacing ahead of schedule."
        ),
    },
    {
        "id": "overspent_drivers",
        "label": "Overspent Categories & Drivers",
        "description": "Identify over-budget categories and the specific Plaid transactions driving them.",
        "prompt": (
            "Analyze our current month budgets and synced Plaid transactions to identify any categories "
            "that are currently over budget (or within 10% of their limit). List the specific "
            "transactions driving the overspend in each category."
        ),
    },
    {
        "id": "monthly_rollup",
        "label": "Monthly Cashflow & Action Items",
        "description": "Executive cashflow summary + 3 concrete household action items to pin.",
        "prompt": (
            "Provide a complete Monthly Household Rollup from our Plaid data: summarize total income, total expenses, "
            "net savings rate, top 3 budget wins, top 3 areas of concern, and propose 3 concrete "
            "action items for the two of us to discuss and pin to our board."
        ),
    },
]

DEFAULT_BUDGET_CATEGORIES = [
    {"name": "Mortgage / Rent", "group_name": "Fixed", "monthly_budget": 2200.0, "is_income": False, "is_transfer": False},
    {"name": "Utilities & Internet", "group_name": "Fixed", "monthly_budget": 340.0, "is_income": False, "is_transfer": False},
    {"name": "Subscriptions", "group_name": "Fixed", "monthly_budget": 115.0, "is_income": False, "is_transfer": False},
    {"name": "Groceries", "group_name": "Flexible", "monthly_budget": 850.0, "is_income": False, "is_transfer": False},
    {"name": "Dining Out", "group_name": "Flexible", "monthly_budget": 400.0, "is_income": False, "is_transfer": False},
    {"name": "Gas & Auto", "group_name": "Flexible", "monthly_budget": 260.0, "is_income": False, "is_transfer": False},
    {"name": "Shopping & Household", "group_name": "Flexible", "monthly_budget": 350.0, "is_income": False, "is_transfer": False},
    {"name": "Healthcare & Fitness", "group_name": "Flexible", "monthly_budget": 180.0, "is_income": False, "is_transfer": False},
    {"name": "Moving / Boston Relocation", "group_name": "One-Off Goal", "monthly_budget": 1500.0, "is_income": False, "is_transfer": False},
    {"name": "Uncategorized", "group_name": "Flexible", "monthly_budget": 0.0, "is_income": False, "is_transfer": False},
    {"name": "Paycheck / Income", "group_name": "Income", "monthly_budget": 9850.0, "is_income": True, "is_transfer": False},
    {"name": "Transfer / Credit Card Payment", "group_name": "Transfer", "monthly_budget": 0.0, "is_income": False, "is_transfer": True},
]

DEFAULT_MERCHANT_RULES = [
    {"merchant_pattern": "H-E-B", "category_name": "Groceries", "created_by_name": "System"},
    {"merchant_pattern": "StreamMax", "category_name": "Subscriptions", "created_by_name": "System"},
    {"merchant_pattern": "U-Haul", "category_name": "Moving / Boston Relocation", "created_by_name": "System"},
    {"merchant_pattern": "PodStorage", "category_name": "Moving / Boston Relocation", "created_by_name": "System"},
]


class HouseholdSetting(Base):
    __tablename__ = "household_settings"

    id = Column(Integer, primary_key=True, index=True)
    context_prompt = Column(Text, nullable=False, default=DEFAULT_HOUSEHOLD_CONTEXT)
    presets_json = Column(
        Text, nullable=False, default=lambda: json.dumps(DEFAULT_PRESETS)
    )
    updated_by = Column(String(255), nullable=False, default="System")
    updated_at = Column(DateTime, nullable=False, default=_utcnow, onupdate=_utcnow)


class Thread(Base):
    __tablename__ = "threads"

    id = Column(Integer, primary_key=True, index=True)
    title = Column(String(255), nullable=False)
    created_by_email = Column(String(255), nullable=False)
    created_by_name = Column(String(255), nullable=False)
    created_at = Column(DateTime, nullable=False, default=_utcnow)
    updated_at = Column(DateTime, nullable=False, default=_utcnow, onupdate=_utcnow)

    messages = relationship(
        "Message",
        back_populates="thread",
        cascade="all, delete-orphan",
        order_by="Message.created_at.asc()",
    )


class Message(Base):
    __tablename__ = "messages"

    id = Column(Integer, primary_key=True, index=True)
    thread_id = Column(Integer, ForeignKey("threads.id", ondelete="CASCADE"), nullable=False, index=True)
    role = Column(String(50), nullable=False)  # 'user' | 'assistant'
    author_name = Column(String(255), nullable=False)
    author_email = Column(String(255), nullable=False)
    content_markdown = Column(Text, nullable=False)
    tool_calls_json = Column(Text, nullable=False, default="[]")
    created_at = Column(DateTime, nullable=False, default=_utcnow)

    thread = relationship("Thread", back_populates="messages")


class PinnedItem(Base):
    __tablename__ = "pinned_items"

    id = Column(Integer, primary_key=True, index=True)
    source_message_id = Column(Integer, ForeignKey("messages.id", ondelete="SET NULL"), nullable=True)
    title = Column(String(500), nullable=False)
    notes = Column(Text, nullable=False, default="")
    status = Column(String(50), nullable=False, default="open")  # 'open' | 'done'
    created_by_name = Column(String(255), nullable=False)
    completed_by_name = Column(String(255), nullable=True)
    created_at = Column(DateTime, nullable=False, default=_utcnow)


class PlaidItem(Base):
    """Represents a bank institution connection linked via Plaid Link."""
    __tablename__ = "plaid_items"

    id = Column(Integer, primary_key=True, index=True)
    item_id = Column(String(255), unique=True, nullable=False, index=True)
    institution_id = Column(String(120), nullable=True)
    institution_name = Column(String(255), nullable=False, default="Linked Institution")
    access_token = Column(String(500), nullable=False)
    sync_cursor = Column(Text, nullable=False, default="")
    created_by_name = Column(String(255), nullable=False, default="System")
    needs_reauth = Column(Boolean, nullable=False, default=False)
    last_error = Column(Text, nullable=True)
    last_synced_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, nullable=False, default=_utcnow)


class PlaidAccount(Base):
    """Represents an individual bank or credit card account under a PlaidItem."""
    __tablename__ = "plaid_accounts"

    id = Column(Integer, primary_key=True, index=True)
    account_id = Column(String(255), unique=True, nullable=False, index=True)
    item_id = Column(String(255), nullable=False, index=True)
    institution_name = Column(String(255), nullable=False, default="Linked Institution")
    name = Column(String(255), nullable=False)
    official_name = Column(String(255), nullable=True)
    type = Column(String(100), nullable=False, default="depository")
    subtype = Column(String(100), nullable=False, default="checking")
    mask = Column(String(20), nullable=True)
    current_balance = Column(Float, nullable=False, default=0.0)
    available_balance = Column(Float, nullable=True)
    iso_currency_code = Column(String(10), nullable=False, default="USD")
    updated_at = Column(DateTime, nullable=False, default=_utcnow, onupdate=_utcnow)


class BudgetCategory(Base):
    """Household budget category and monthly budget target."""
    __tablename__ = "budget_categories"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(120), unique=True, nullable=False, index=True)
    group_name = Column(String(100), nullable=False, default="Flexible")
    monthly_budget = Column(Float, nullable=False, default=0.0)
    is_income = Column(Boolean, nullable=False, default=False)
    is_transfer = Column(Boolean, nullable=False, default=False)
    created_at = Column(DateTime, nullable=False, default=_utcnow)


class MerchantRule(Base):
    """Deterministic merchant-to-category rule applied during Plaid sync or user categorization."""
    __tablename__ = "merchant_rules"

    id = Column(Integer, primary_key=True, index=True)
    merchant_pattern = Column(String(255), unique=True, nullable=False, index=True)
    category_name = Column(String(120), nullable=False)
    created_by_name = Column(String(255), nullable=False, default="System")
    created_at = Column(DateTime, nullable=False, default=_utcnow)


class Transaction(Base):
    """Bank transaction pulled from Plaid /transactions/sync and stored locally for categorization."""
    __tablename__ = "transactions"

    id = Column(Integer, primary_key=True, index=True)
    transaction_id = Column(String(255), unique=True, nullable=False, index=True)
    account_id = Column(String(255), nullable=False, index=True)
    account_name = Column(String(255), nullable=False, default="Joint Checking")
    date = Column(String(20), nullable=False, index=True)  # YYYY-MM-DD
    name = Column(String(500), nullable=False)
    merchant_name = Column(String(255), nullable=False, index=True)
    # Plaid sign convention: positive = outflow (expense), negative = inflow (income / refund)
    amount = Column(Float, nullable=False)
    iso_currency_code = Column(String(10), nullable=False, default="USD")
    pending = Column(Boolean, nullable=False, default=False)

    # Raw Plaid personal_finance_category metadata
    plaid_primary_category = Column(String(120), nullable=False, default="")
    plaid_detailed_category = Column(String(150), nullable=False, default="")
    plaid_confidence = Column(String(50), nullable=False, default="HIGH")

    # Local household categorization
    category = Column(String(120), nullable=False, index=True, default="Uncategorized")
    category_source = Column(String(50), nullable=False, default="plaid")  # 'plaid' | 'rule' | 'manual' | 'ai'
    needs_review = Column(Boolean, nullable=False, default=False, index=True)
    notes = Column(Text, nullable=False, default="")
    updated_by = Column(String(255), nullable=True)
    created_at = Column(DateTime, nullable=False, default=_utcnow)
    updated_at = Column(DateTime, nullable=False, default=_utcnow, onupdate=_utcnow)


def _run_lightweight_migrations() -> None:
    """Safely add newly introduced columns to existing SQLite tables without data loss."""
    if not settings.database_url.startswith("sqlite:///"):
        return
    with engine.begin() as conn:
        cols = {
            row[1]
            for row in conn.execute(text("PRAGMA table_info(plaid_items)")).fetchall()
        }
        if cols:
            if "needs_reauth" not in cols:
                conn.execute(
                    text(
                        "ALTER TABLE plaid_items ADD COLUMN needs_reauth BOOLEAN NOT NULL DEFAULT 0"
                    )
                )
            if "last_error" not in cols:
                conn.execute(
                    text("ALTER TABLE plaid_items ADD COLUMN last_error TEXT")
                )


def init_db() -> None:
    Base.metadata.create_all(bind=engine)
    _run_lightweight_migrations()
    with SessionLocal() as db:
        setting = db.query(HouseholdSetting).first()
        if not setting:
            setting = HouseholdSetting(
                context_prompt=DEFAULT_HOUSEHOLD_CONTEXT,
                presets_json=json.dumps(DEFAULT_PRESETS),
                updated_by="System",
            )
            db.add(setting)
            db.commit()
        elif "Monarch Money" in (setting.context_prompt or ""):
            setting.context_prompt = DEFAULT_HOUSEHOLD_CONTEXT
            setting.presets_json = json.dumps(DEFAULT_PRESETS)
            db.commit()

        if db.query(BudgetCategory).count() == 0:
            for cat in DEFAULT_BUDGET_CATEGORIES:
                db.add(BudgetCategory(**cat))
            db.commit()

        if db.query(MerchantRule).count() == 0:
            for rule in DEFAULT_MERCHANT_RULES:
                db.add(MerchantRule(**rule))
            db.commit()


def get_db() -> Generator[Session, None, None]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
