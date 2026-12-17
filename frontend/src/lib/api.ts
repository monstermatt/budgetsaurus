export interface PresetButton {
  id: string;
  label: string;
  description: string;
  prompt: string;
}

export interface HouseholdSettings {
  context_prompt: string;
  presets: PresetButton[];
  updated_by: string;
  updated_at: string;
}

export interface ThreadSummary {
  id: number;
  title: string;
  created_by_email: string;
  created_by_name: string;
  created_at: string;
  updated_at: string;
  message_count: number;
}

export interface ChatMessage {
  id: number;
  thread_id: number;
  role: "user" | "assistant";
  author_name: string;
  author_email: string;
  content_markdown: string;
  tool_calls: string[];
  created_at: string;
}

export interface ThreadDetail {
  id: number;
  title: string;
  created_by_email: string;
  created_by_name: string;
  created_at: string;
  updated_at: string;
  messages: ChatMessage[];
}

export interface PinnedItem {
  id: number;
  source_message_id: number | null;
  title: string;
  notes: string;
  status: "open" | "done";
  created_by_name: string;
  completed_by_name: string | null;
  created_at: string;
}

export interface HouseholdUser {
  name: string;
  email: string;
}

export interface PlaidItemSummary {
  id: number;
  item_id: string;
  institution_id: string | null;
  institution_name: string;
  is_demo: boolean;
  needs_reauth?: boolean;
  last_error?: string | null;
  account_count: number;
  transaction_count: number;
  last_synced_at: string | null;
  created_by_name: string;
  created_at: string;
}

export interface PlaidConfigStatus {
  plaid_configured: boolean;
  plaid_env: string;
  redirect_uri_configured?: boolean;
  days_requested?: number;
  sync_interval_hours?: number;
  linked_items_count: number;
  accounts_count: number;
  transactions_count: number;
  needs_review_count: number;
  merchant_rules_count: number;
  last_sync_at: string | null;
}

export interface PlaidAccount {
  id: number;
  account_id: string;
  item_id: string;
  institution_name: string;
  name: string;
  official_name: string | null;
  type: string;
  subtype: string;
  mask: string | null;
  current_balance: number;
  available_balance: number | null;
  iso_currency_code: string;
  updated_at: string;
}

export interface PlaidTransaction {
  id: number;
  transaction_id: string;
  account_id: string;
  account_name: string;
  date: string;
  name: string;
  merchant_name: string;
  amount: number;
  iso_currency_code: string;
  pending: boolean;
  plaid_primary_category: string;
  plaid_detailed_category: string;
  plaid_confidence: string;
  category: string;
  category_source: string;
  needs_review: boolean;
  notes: string;
  updated_by: string | null;
  updated_at: string;
}

export interface BudgetCategory {
  id: number;
  name: string;
  group_name: string;
  monthly_budget: number;
  is_income: boolean;
  is_transfer: boolean;
}

export interface MerchantRule {
  id: number;
  merchant_pattern: string;
  category_name: string;
  created_by_name: string;
  created_at: string;
}

export interface CategoryBudgetProgress {
  category: string;
  group: string;
  budgeted: number;
  actual: number;
  remaining: number;
  utilization_pct: number;
  transaction_count: number;
}

export interface CashflowAndBudgetSummary {
  month: string;
  days_elapsed_pct: number;
  total_income: number;
  total_expenses_including_moving: number;
  total_expenses_excluding_moving: number;
  net_savings_including_moving: number;
  net_savings_excluding_moving: number;
  savings_rate_including_moving_pct: number;
  savings_rate_excluding_moving_pct: number;
  needs_review_count: number;
  total_transactions_count: number;
  categories: CategoryBudgetProgress[];
}

// All browser requests go through the authenticated Next.js Server Proxy (/api/backend/...)
const API_BASE = "/api/backend";

function buildHeaders(user: HouseholdUser): HeadersInit {
  return {
    "Content-Type": "application/json",
    "X-User-Email": user.email,
    "X-User-Name": user.name,
  };
}

async function extractErrorMessage(res: Response): Promise<string> {
  const raw = await res.text();
  try {
    const parsed = JSON.parse(raw);
    if (typeof parsed?.detail === "string") return parsed.detail;
    if (typeof parsed?.message === "string") return parsed.message;
  } catch {
    // Plain text response
  }
  return raw || `Request failed (${res.status})`;
}

export async function fetchHouseholdSettings(
  user: HouseholdUser
): Promise<HouseholdSettings> {
  const res = await fetch(`${API_BASE}/settings`, {
    headers: buildHeaders(user),
    cache: "no-store",
  });
  if (!res.ok) throw new Error(await extractErrorMessage(res));
  return res.json();
}

export async function saveHouseholdSettings(
  user: HouseholdUser,
  payload: { context_prompt: string; presets: PresetButton[] }
): Promise<HouseholdSettings> {
  const res = await fetch(`${API_BASE}/settings`, {
    method: "PUT",
    headers: buildHeaders(user),
    body: JSON.stringify(payload),
  });
  if (!res.ok) throw new Error(await extractErrorMessage(res));
  return res.json();
}

export async function fetchPlaidStatus(
  user: HouseholdUser
): Promise<PlaidConfigStatus> {
  const res = await fetch(`${API_BASE}/plaid/status`, {
    headers: buildHeaders(user),
    cache: "no-store",
  });
  if (!res.ok) throw new Error(await extractErrorMessage(res));
  return res.json();
}

export async function createPlaidLinkToken(
  user: HouseholdUser,
  itemDbId?: number
): Promise<{
  link_token: string;
  plaid_env: string;
  plaid_configured: boolean;
  redirect_uri?: string | null;
  mode?: "create" | "update";
}> {
  const res = await fetch(`${API_BASE}/plaid/link-token`, {
    method: "POST",
    headers: buildHeaders(user),
    body: JSON.stringify(itemDbId ? { item_db_id: itemDbId } : {}),
  });
  if (!res.ok) throw new Error(await extractErrorMessage(res));
  return res.json();
}

export async function exchangePlaidPublicToken(
  user: HouseholdUser,
  payload: {
    public_token: string;
    institution_id?: string;
    institution_name?: string;
  }
): Promise<{
  item_id: string;
  institution_name: string;
  sync_summary: {
    added: number;
    modified: number;
    removed: number;
    pending_initial_history?: boolean;
  };
}> {
  const res = await fetch(`${API_BASE}/plaid/exchange-token`, {
    method: "POST",
    headers: buildHeaders(user),
    body: JSON.stringify(payload),
  });
  if (!res.ok) throw new Error(await extractErrorMessage(res));
  return res.json();
}

export async function syncSinglePlaidItem(
  user: HouseholdUser,
  itemDbId: number
): Promise<{
  status: string;
  institution_name: string;
  added: number;
  modified: number;
  removed: number;
  mode: string;
  pending_initial_history?: boolean;
}> {
  const res = await fetch(`${API_BASE}/plaid/items/${itemDbId}/sync`, {
    method: "POST",
    headers: buildHeaders(user),
  });
  if (!res.ok) throw new Error(await extractErrorMessage(res));
  return res.json();
}

export async function syncPlaidTransactions(
  user: HouseholdUser
): Promise<{
  status: string;
  items_synced: number;
  items_failed?: number;
  added: number;
  modified: number;
  removed: number;
  synced_at: string;
  mode: string;
  errors?: Array<{
    item_id: string;
    institution_name: string;
    error_code?: string;
    message: string;
    needs_reauth?: boolean;
  }>;
}> {
  const res = await fetch(`${API_BASE}/plaid/sync`, {
    method: "POST",
    headers: buildHeaders(user),
  });
  if (!res.ok) throw new Error(await extractErrorMessage(res));
  return res.json();
}

export async function seedPlaidSandbox(
  user: HouseholdUser
): Promise<{
  mode: string;
  institution_name: string;
  transactions_seeded: number;
}> {
  const res = await fetch(`${API_BASE}/plaid/seed-sandbox`, {
    method: "POST",
    headers: buildHeaders(user),
  });
  if (!res.ok) throw new Error(await extractErrorMessage(res));
  return res.json();
}

export async function purgeDemoPlaidData(
  user: HouseholdUser
): Promise<{
  status: string;
  items_removed: number;
  accounts_removed: number;
  transactions_removed: number;
}> {
  const res = await fetch(`${API_BASE}/plaid/purge-demo`, {
    method: "POST",
    headers: buildHeaders(user),
  });
  if (!res.ok) throw new Error(await extractErrorMessage(res));
  return res.json();
}

export async function fetchPlaidItems(
  user: HouseholdUser
): Promise<PlaidItemSummary[]> {
  const res = await fetch(`${API_BASE}/plaid/items`, {
    headers: buildHeaders(user),
    cache: "no-store",
  });
  if (!res.ok) throw new Error(await extractErrorMessage(res));
  return res.json();
}

export async function deletePlaidItem(
  user: HouseholdUser,
  itemDbId: number
): Promise<{
  status: string;
  institution_name: string;
  accounts_removed: number;
  transactions_removed: number;
}> {
  const res = await fetch(`${API_BASE}/plaid/items/${itemDbId}`, {
    method: "DELETE",
    headers: buildHeaders(user),
  });
  if (!res.ok) throw new Error(await extractErrorMessage(res));
  return res.json();
}

export async function fetchPlaidAccounts(
  user: HouseholdUser
): Promise<PlaidAccount[]> {
  const res = await fetch(`${API_BASE}/plaid/accounts`, {
    headers: buildHeaders(user),
    cache: "no-store",
  });
  if (!res.ok) throw new Error(await extractErrorMessage(res));
  return res.json();
}

export async function fetchTransactions(
  user: HouseholdUser,
  filters?: {
    category?: string;
    needs_review?: boolean;
    search?: string;
  }
): Promise<PlaidTransaction[]> {
  const params = new URLSearchParams();
  if (filters?.category) params.set("category", filters.category);
  if (filters?.needs_review !== undefined)
    params.set("needs_review", String(filters.needs_review));
  if (filters?.search) params.set("search", filters.search);
  const qs = params.toString() ? `?${params.toString()}` : "";

  const res = await fetch(`${API_BASE}/transactions${qs}`, {
    headers: buildHeaders(user),
    cache: "no-store",
  });
  if (!res.ok) throw new Error(await extractErrorMessage(res));
  return res.json();
}

export async function updateTransaction(
  user: HouseholdUser,
  transactionId: number,
  payload: {
    category?: string;
    notes?: string;
    needs_review?: boolean;
    create_rule_for_merchant?: boolean;
  }
): Promise<PlaidTransaction> {
  const res = await fetch(`${API_BASE}/transactions/${transactionId}`, {
    method: "PATCH",
    headers: buildHeaders(user),
    body: JSON.stringify(payload),
  });
  if (!res.ok) throw new Error(await extractErrorMessage(res));
  return res.json();
}

export async function fetchCategories(
  user: HouseholdUser
): Promise<BudgetCategory[]> {
  const res = await fetch(`${API_BASE}/categories`, {
    headers: buildHeaders(user),
    cache: "no-store",
  });
  if (!res.ok) throw new Error(await extractErrorMessage(res));
  return res.json();
}

export async function createCategory(
  user: HouseholdUser,
  payload: {
    name: string;
    group_name: string;
    monthly_budget: number;
    is_income?: boolean;
    is_transfer?: boolean;
  }
): Promise<BudgetCategory> {
  const res = await fetch(`${API_BASE}/categories`, {
    method: "POST",
    headers: buildHeaders(user),
    body: JSON.stringify(payload),
  });
  if (!res.ok) throw new Error(await extractErrorMessage(res));
  return res.json();
}

export async function updateCategoryBudget(
  user: HouseholdUser,
  categoryId: number,
  payload: { monthly_budget?: number; group_name?: string }
): Promise<BudgetCategory> {
  const res = await fetch(`${API_BASE}/categories/${categoryId}`, {
    method: "PATCH",
    headers: buildHeaders(user),
    body: JSON.stringify(payload),
  });
  if (!res.ok) throw new Error(await extractErrorMessage(res));
  return res.json();
}

export async function fetchMerchantRules(
  user: HouseholdUser
): Promise<MerchantRule[]> {
  const res = await fetch(`${API_BASE}/rules`, {
    headers: buildHeaders(user),
    cache: "no-store",
  });
  if (!res.ok) throw new Error(await extractErrorMessage(res));
  return res.json();
}

export async function createMerchantRule(
  user: HouseholdUser,
  payload: {
    merchant_pattern: string;
    category_name: string;
    apply_to_existing?: boolean;
  }
): Promise<MerchantRule> {
  const res = await fetch(`${API_BASE}/rules`, {
    method: "POST",
    headers: buildHeaders(user),
    body: JSON.stringify(payload),
  });
  if (!res.ok) throw new Error(await extractErrorMessage(res));
  return res.json();
}

export async function deleteMerchantRule(
  user: HouseholdUser,
  ruleId: number
): Promise<void> {
  const res = await fetch(`${API_BASE}/rules/${ruleId}`, {
    method: "DELETE",
    headers: buildHeaders(user),
  });
  if (!res.ok) throw new Error(await extractErrorMessage(res));
}

export async function fetchCashflowSummary(
  user: HouseholdUser,
  month?: string
): Promise<CashflowAndBudgetSummary> {
  const qs = month ? `?month=${encodeURIComponent(month)}` : "";
  const res = await fetch(`${API_BASE}/cashflow${qs}`, {
    headers: buildHeaders(user),
    cache: "no-store",
  });
  if (!res.ok) throw new Error(await extractErrorMessage(res));
  return res.json();
}

export async function fetchThreads(
  user: HouseholdUser
): Promise<ThreadSummary[]> {
  const res = await fetch(`${API_BASE}/threads`, {
    headers: buildHeaders(user),
    cache: "no-store",
  });
  if (!res.ok) throw new Error(await extractErrorMessage(res));
  return res.json();
}

export async function createThread(
  user: HouseholdUser,
  title: string
): Promise<ThreadDetail> {
  const res = await fetch(`${API_BASE}/threads`, {
    method: "POST",
    headers: buildHeaders(user),
    body: JSON.stringify({ title }),
  });
  if (!res.ok) throw new Error(await extractErrorMessage(res));
  return res.json();
}

export async function fetchThreadDetail(
  user: HouseholdUser,
  threadId: number
): Promise<ThreadDetail> {
  const res = await fetch(`${API_BASE}/threads/${threadId}`, {
    headers: buildHeaders(user),
    cache: "no-store",
  });
  if (!res.ok) throw new Error(await extractErrorMessage(res));
  return res.json();
}

export async function sendThreadMessage(
  user: HouseholdUser,
  threadId: number,
  prompt: string,
  presetId?: string
): Promise<{
  user_message: ChatMessage;
  assistant_message: ChatMessage;
}> {
  const res = await fetch(`${API_BASE}/threads/${threadId}/messages`, {
    method: "POST",
    headers: buildHeaders(user),
    body: JSON.stringify({ prompt, preset_id: presetId }),
  });
  if (!res.ok) throw new Error(await extractErrorMessage(res));
  return res.json();
}

export async function fetchPinnedItems(
  user: HouseholdUser
): Promise<PinnedItem[]> {
  const res = await fetch(`${API_BASE}/pins`, {
    headers: buildHeaders(user),
    cache: "no-store",
  });
  if (!res.ok) throw new Error(await extractErrorMessage(res));
  return res.json();
}

export async function createPinnedItem(
  user: HouseholdUser,
  payload: { title: string; notes?: string; source_message_id?: number }
): Promise<PinnedItem> {
  const res = await fetch(`${API_BASE}/pins`, {
    method: "POST",
    headers: buildHeaders(user),
    body: JSON.stringify(payload),
  });
  if (!res.ok) throw new Error(await extractErrorMessage(res));
  return res.json();
}

export async function togglePinnedItemStatus(
  user: HouseholdUser,
  pinId: number,
  status: "open" | "done"
): Promise<PinnedItem> {
  const res = await fetch(`${API_BASE}/pins/${pinId}`, {
    method: "PATCH",
    headers: buildHeaders(user),
    body: JSON.stringify({ status }),
  });
  if (!res.ok) throw new Error(await extractErrorMessage(res));
  return res.json();
}

export async function deletePinnedItem(
  user: HouseholdUser,
  pinId: number
): Promise<void> {
  const res = await fetch(`${API_BASE}/pins/${pinId}`, {
    method: "DELETE",
    headers: buildHeaders(user),
  });
  if (!res.ok) throw new Error(await extractErrorMessage(res));
}
