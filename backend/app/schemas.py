from datetime import datetime
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field


class PresetButtonSchema(BaseModel):
    id: str
    label: str
    description: str
    prompt: str


class HouseholdSettingResponse(BaseModel):
    context_prompt: str
    presets: List[PresetButtonSchema]
    updated_by: str
    updated_at: datetime


class HouseholdSettingUpdate(BaseModel):
    context_prompt: str = Field(..., min_length=1)
    presets: List[PresetButtonSchema]


class MessageResponse(BaseModel):
    id: int
    thread_id: int
    role: str
    author_name: str
    author_email: str
    content_markdown: str
    tool_calls: List[str]
    created_at: datetime


class ThreadSummaryResponse(BaseModel):
    id: int
    title: str
    created_by_email: str
    created_by_name: str
    created_at: datetime
    updated_at: datetime
    message_count: int


class ThreadDetailResponse(BaseModel):
    id: int
    title: str
    created_by_email: str
    created_by_name: str
    created_at: datetime
    updated_at: datetime
    messages: List[MessageResponse]


class ThreadCreateRequest(BaseModel):
    title: str = Field(..., min_length=1, max_length=255)


class ChatRequest(BaseModel):
    prompt: str = Field(..., min_length=1)
    preset_id: Optional[str] = None


class ChatTurnResponse(BaseModel):
    user_message: MessageResponse
    assistant_message: MessageResponse
    sync_status: Dict[str, Any]


class PinnedItemCreateRequest(BaseModel):
    title: str = Field(..., min_length=1, max_length=500)
    notes: str = ""
    source_message_id: Optional[int] = None


class PinnedItemUpdateRequest(BaseModel):
    title: Optional[str] = None
    notes: Optional[str] = None
    status: Optional[str] = None  # 'open' | 'done'


class PinnedItemResponse(BaseModel):
    id: int
    source_message_id: Optional[int]
    title: str
    notes: str
    status: str
    created_by_name: str
    completed_by_name: Optional[str]
    created_at: datetime


# ==============================================================================
# Plaid Link, Accounts, Transactions, Categories & Budgets Schemas
# ==============================================================================
class PlaidLinkTokenRequest(BaseModel):
    item_db_id: Optional[int] = None


class PlaidLinkTokenResponse(BaseModel):
    link_token: str
    plaid_env: str
    plaid_configured: bool
    redirect_uri: Optional[str] = None
    mode: str = "create"


class PlaidExchangeTokenRequest(BaseModel):
    public_token: str = Field(..., min_length=1)
    institution_id: Optional[str] = None
    institution_name: Optional[str] = "Linked Bank"


class PlaidItemResponse(BaseModel):
    id: int
    item_id: str
    institution_id: Optional[str] = None
    institution_name: str
    is_demo: bool = False
    needs_reauth: bool = False
    last_error: Optional[str] = None
    account_count: int = 0
    transaction_count: int = 0
    last_synced_at: Optional[datetime]
    created_by_name: str
    created_at: datetime


class PlaidAccountResponse(BaseModel):
    id: int
    account_id: str
    item_id: str
    institution_name: str
    name: str
    official_name: Optional[str]
    type: str
    subtype: str
    mask: Optional[str]
    current_balance: float
    available_balance: Optional[float]
    iso_currency_code: str
    updated_at: datetime


class TransactionResponse(BaseModel):
    id: int
    transaction_id: str
    account_id: str
    account_name: str
    date: str
    name: str
    merchant_name: str
    amount: float
    iso_currency_code: str
    pending: bool
    plaid_primary_category: str
    plaid_detailed_category: str
    plaid_confidence: str
    category: str
    category_source: str
    needs_review: bool
    notes: str
    updated_by: Optional[str]
    updated_at: datetime


class TransactionUpdateRequest(BaseModel):
    category: Optional[str] = None
    notes: Optional[str] = None
    needs_review: Optional[bool] = None
    create_rule_for_merchant: bool = False


class BudgetCategoryResponse(BaseModel):
    id: int
    name: str
    group_name: str
    monthly_budget: float
    is_income: bool
    is_transfer: bool


class BudgetCategoryCreateRequest(BaseModel):
    name: str = Field(..., min_length=1, max_length=120)
    group_name: str = "Flexible"
    monthly_budget: float = 0.0
    is_income: bool = False
    is_transfer: bool = False


class BudgetCategoryUpdateRequest(BaseModel):
    monthly_budget: Optional[float] = None
    group_name: Optional[str] = None


class MerchantRuleResponse(BaseModel):
    id: int
    merchant_pattern: str
    category_name: str
    created_by_name: str
    created_at: datetime


class MerchantRuleCreateRequest(BaseModel):
    merchant_pattern: str = Field(..., min_length=1, max_length=255)
    category_name: str = Field(..., min_length=1, max_length=120)
    apply_to_existing: bool = True


class CategoryBudgetProgress(BaseModel):
    category: str
    group: str
    budgeted: float
    actual: float
    remaining: float
    utilization_pct: float
    transaction_count: int


class CashflowAndBudgetSummaryResponse(BaseModel):
    month: str
    days_elapsed_pct: float
    total_income: float
    total_expenses_including_moving: float
    total_expenses_excluding_moving: float
    net_savings_including_moving: float
    net_savings_excluding_moving: float
    savings_rate_including_moving_pct: float
    savings_rate_excluding_moving_pct: float
    needs_review_count: int
    total_transactions_count: int
    categories: List[CategoryBudgetProgress]
