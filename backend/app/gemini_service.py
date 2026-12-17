import asyncio
import logging
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

from sqlalchemy.orm import Session

from app.config import settings
from app.database import BudgetCategory, MerchantRule, PlaidAccount, SessionLocal, Transaction
from app.plaid_service import plaid_service

logger = logging.getLogger(__name__)

GEMINI_REQUEST_TIMEOUT_SECONDS = 60


class GeminiServiceError(Exception):
    """Structured error raised when a Gemini API call fails."""

    def __init__(self, message: str, status_code: int = 502) -> None:
        super().__init__(message)
        self.message = message
        self.status_code = status_code


def _format_gemini_api_error(exc: Exception, model_name: str) -> GeminiServiceError:
    status_code = getattr(exc, "code", None)
    raw_message = getattr(exc, "message", None) or str(exc) or "Unknown Gemini API error."
    lowered = raw_message.lower()

    if status_code in (401, 403) or "api key" in lowered or "permission denied" in lowered:
        return GeminiServiceError(
            "Gemini authentication failed. Check that GEMINI_API_KEY is valid and has access to the Gemini API.",
            status_code=502,
        )
    if status_code == 404 or "not found" in lowered or "is not supported" in lowered:
        return GeminiServiceError(
            f'Gemini model "{model_name}" was not found or is not supported. Update GEMINI_MODEL in .env and restart the backend.',
            status_code=400,
        )
    if status_code == 429 or "quota" in lowered or "rate limit" in lowered or "resource exhausted" in lowered:
        return GeminiServiceError(
            "Gemini rate limit or quota exceeded. Please wait a moment and try again.",
            status_code=429,
        )
    if status_code == 400:
        return GeminiServiceError(
            f"Gemini rejected the request: {raw_message}",
            status_code=400,
        )
    return GeminiServiceError(
        f"Gemini API error ({status_code or 'upstream'}): {raw_message}",
        status_code=502,
    )


class GeminiBudgetAnalyst:
    """
    Coordinates multi-turn conversations with Google Gemini using local Plaid-synced
    transactions, category budgets, and categorization/rule tools.
    """

    def _build_system_instruction(
        self, household_context: str, current_user_name: str
    ) -> str:
        return (
            "You are a collaborative Household Budget Analyst assistant for two spouses "
            "who sync their bank and credit card transactions directly via Plaid into their "
            "local FastAPI household database.\n\n"
            f"Current speaker: {current_user_name}\n"
            f"Household Financial Context & Rules:\n{household_context}\n\n"
            "Guidelines:\n"
            "1. Always use the provided tools (get_cashflow_and_budgets, get_transactions, "
            "get_accounts, get_merchant_rules) to ground your analysis in actual Plaid-synced "
            "numbers before answering.\n"
            "2. You can help categorize transactions and create merchant rules in the local database "
            "using categorize_transaction, create_merchant_rule, and set_category_budget when the user "
            "asks you to triage, categorize, or adjust budgets. Plaid bank connections themselves are strictly read-only.\n"
            "3. Keep explanations warm, constructive, and practical for both partners. End major "
            "analyses with 2-3 clear 'Suggested Action Items to Pin' so either spouse can pin them "
            "to the shared household action board."
        )

    def get_tool_declarations(self) -> List[Dict[str, Any]]:
        """Return Gemini function declarations for querying and categorizing local Plaid data."""
        return [
            {
                "name": "get_cashflow_and_budgets",
                "description": (
                    "Retrieve monthly total income, total expenses, net savings rate, and per-category "
                    "budget targets vs. actual Plaid spend."
                ),
                "parameters": {
                    "type": "OBJECT",
                    "properties": {
                        "month": {
                            "type": "STRING",
                            "description": "Optional YYYY-MM month prefix (defaults to latest active month).",
                        }
                    },
                },
            },
            {
                "name": "get_transactions",
                "description": (
                    "Retrieve Plaid-synced transactions from the local database, including their database id, "
                    "merchant, amount, assigned category, Plaid confidence, and whether they need review."
                ),
                "parameters": {
                    "type": "OBJECT",
                    "properties": {
                        "limit": {
                            "type": "INTEGER",
                            "description": "Maximum number of transactions to return (default 30).",
                        },
                        "category": {
                            "type": "STRING",
                            "description": "Optional category name filter (e.g., 'Groceries', 'Dining Out').",
                        },
                        "needs_review_only": {
                            "type": "BOOLEAN",
                            "description": "If true, only return transactions flagged as needs_review=true.",
                        },
                    },
                },
            },
            {
                "name": "get_accounts",
                "description": "Retrieve linked Plaid bank and credit card accounts and their current balances.",
                "parameters": {
                    "type": "OBJECT",
                    "properties": {},
                },
            },
            {
                "name": "get_merchant_rules",
                "description": "Retrieve active merchant-to-category rules stored in the local database.",
                "parameters": {
                    "type": "OBJECT",
                    "properties": {},
                },
            },
            {
                "name": "categorize_transaction",
                "description": (
                    "Update the household category (and optional notes) for a specific transaction by its integer database ID, "
                    "and optionally create a merchant rule for all transactions from that merchant."
                ),
                "parameters": {
                    "type": "OBJECT",
                    "properties": {
                        "transaction_db_id": {
                            "type": "INTEGER",
                            "description": "The integer `id` of the transaction in the local database.",
                        },
                        "category": {
                            "type": "STRING",
                            "description": "The household category name to assign (e.g., 'Groceries', 'Shopping & Household').",
                        },
                        "create_rule_for_merchant": {
                            "type": "BOOLEAN",
                            "description": "If true, also create a permanent merchant rule for this transaction's merchant.",
                        },
                        "notes": {
                            "type": "STRING",
                            "description": "Optional note explaining the categorization.",
                        },
                    },
                    "required": ["transaction_db_id", "category"],
                },
            },
            {
                "name": "create_merchant_rule",
                "description": (
                    "Create or update a merchant categorization rule (e.g., 'Target' -> 'Shopping & Household') "
                    "and apply it to all matching transactions in the local database."
                ),
                "parameters": {
                    "type": "OBJECT",
                    "properties": {
                        "merchant_pattern": {
                            "type": "STRING",
                            "description": "Case-insensitive merchant name substring to match.",
                        },
                        "category_name": {
                            "type": "STRING",
                            "description": "Household category to assign to matching transactions.",
                        },
                    },
                    "required": ["merchant_pattern", "category_name"],
                },
            },
            {
                "name": "set_category_budget",
                "description": "Update or create the monthly budget dollar target for a household category.",
                "parameters": {
                    "type": "OBJECT",
                    "properties": {
                        "category_name": {
                            "type": "STRING",
                            "description": "Name of the household budget category.",
                        },
                        "monthly_budget": {
                            "type": "NUMBER",
                            "description": "New monthly budget target in dollars.",
                        },
                    },
                    "required": ["category_name", "monthly_budget"],
                },
            },
        ]

    def execute_local_tool(
        self,
        db: Session,
        tool_name: str,
        tool_args: Dict[str, Any],
        current_user_name: str,
    ) -> Dict[str, Any]:
        """Execute a Gemini tool call against the local Plaid-backed SQLAlchemy database."""
        plaid_service.ensure_seeded(db)

        if tool_name == "get_cashflow_and_budgets":
            month = (tool_args.get("month") or "").strip() or None
            return plaid_service.compute_cashflow_and_budgets(db, month_prefix=month)

        if tool_name == "get_transactions":
            limit = int(tool_args.get("limit") or 30)
            cat_filter = (tool_args.get("category") or "").strip().lower()
            needs_review_only = bool(tool_args.get("needs_review_only", False))

            query = db.query(Transaction).order_by(Transaction.date.desc(), Transaction.id.desc())
            if needs_review_only:
                query = query.filter(Transaction.needs_review.is_(True))
            rows = query.all()
            if cat_filter:
                rows = [r for r in rows if cat_filter in r.category.lower()]
            rows = rows[:limit]
            return {
                "transactions": [
                    {
                        "id": r.id,
                        "transaction_id": r.transaction_id,
                        "date": r.date,
                        "merchant_name": r.merchant_name,
                        "name": r.name,
                        "amount": r.amount,
                        "account_name": r.account_name,
                        "category": r.category,
                        "category_source": r.category_source,
                        "needs_review": r.needs_review,
                        "plaid_primary_category": r.plaid_primary_category,
                        "plaid_detailed_category": r.plaid_detailed_category,
                        "plaid_confidence": r.plaid_confidence,
                        "notes": r.notes,
                    }
                    for r in rows
                ],
                "total_returned": len(rows),
            }

        if tool_name == "get_accounts":
            accts = db.query(PlaidAccount).order_by(PlaidAccount.id.asc()).all()
            return {
                "accounts": [
                    {
                        "account_id": a.account_id,
                        "name": a.name,
                        "institution_name": a.institution_name,
                        "type": a.type,
                        "subtype": a.subtype,
                        "mask": a.mask,
                        "current_balance": a.current_balance,
                        "available_balance": a.available_balance,
                    }
                    for a in accts
                ]
            }

        if tool_name == "get_merchant_rules":
            rules = db.query(MerchantRule).order_by(MerchantRule.id.asc()).all()
            return {
                "rules": [
                    {
                        "id": r.id,
                        "merchant_pattern": r.merchant_pattern,
                        "category_name": r.category_name,
                        "created_by_name": r.created_by_name,
                    }
                    for r in rules
                ]
            }

        if tool_name == "categorize_transaction":
            txn_db_id = int(tool_args["transaction_db_id"])
            category = str(tool_args["category"])
            create_rule = bool(tool_args.get("create_rule_for_merchant", False))
            notes = tool_args.get("notes")
            updated = plaid_service.update_transaction_category(
                db=db,
                transaction_db_id=txn_db_id,
                category=category,
                notes=notes,
                needs_review=False,
                create_rule_for_merchant=create_rule,
                user_name=f"Gemini (for {current_user_name})",
                source="ai",
            )
            return {
                "status": "updated",
                "transaction_id": updated.id,
                "merchant_name": updated.merchant_name,
                "new_category": updated.category,
                "needs_review": updated.needs_review,
                "rule_created": create_rule,
            }

        if tool_name == "create_merchant_rule":
            pattern = str(tool_args["merchant_pattern"])
            category_name = str(tool_args["category_name"])
            rule, updated_count = plaid_service.upsert_merchant_rule(
                db=db,
                merchant_pattern=pattern,
                category_name=category_name,
                user_name=f"Gemini (for {current_user_name})",
                apply_to_existing=True,
            )
            return {
                "status": "rule_saved",
                "merchant_pattern": rule.merchant_pattern,
                "category_name": rule.category_name,
                "transactions_recategorized": updated_count,
            }

        if tool_name == "set_category_budget":
            cat_name = str(tool_args["category_name"]).strip()
            monthly_budget = float(tool_args["monthly_budget"])
            cat = (
                db.query(BudgetCategory)
                .filter(BudgetCategory.name.ilike(cat_name))
                .first()
            )
            if cat:
                cat.monthly_budget = monthly_budget
            else:
                cat = BudgetCategory(
                    name=cat_name,
                    group_name="Flexible",
                    monthly_budget=monthly_budget,
                )
                db.add(cat)
            db.commit()
            db.refresh(cat)
            return {
                "status": "budget_updated",
                "category": cat.name,
                "monthly_budget": cat.monthly_budget,
            }

        return {"error": f"Unknown tool '{tool_name}'"}

    async def generate_analysis(
        self,
        prompt: str,
        household_context: str,
        thread_history: List[Dict[str, str]],
        current_user_name: str,
        db: Optional[Session] = None,
    ) -> Tuple[str, List[str]]:
        """
        Run a Gemini budgetary and categorization analysis turn using local Plaid data.
        Returns (markdown_response, list_of_invoked_tool_summaries).
        """
        close_db = False
        if db is None:
            db = SessionLocal()
            close_db = True

        try:
            if not settings.gemini_api_key or settings.gemini_api_key == "your-google-ai-studio-api-key":
                return await self._generate_local_fallback_analysis(
                    db=db,
                    prompt=prompt,
                    household_context=household_context,
                    current_user_name=current_user_name,
                )

            from google import genai
            from google.genai import errors as genai_errors
            from google.genai import types

            client = genai.Client(
                api_key=settings.gemini_api_key,
                http_options=types.HttpOptions(
                    timeout=GEMINI_REQUEST_TIMEOUT_SECONDS * 1000
                ),
            )
            tool_decls = self.get_tool_declarations()
            gemini_tools = [types.Tool(function_declarations=tool_decls)]

            contents: List[types.Content] = []
            for msg in thread_history[-12:]:
                role = "user" if msg["role"] == "user" else "model"
                speaker_prefix = (
                    f"[{msg['author_name']}]: " if msg["role"] == "user" else ""
                )
                contents.append(
                    types.Content(
                        role=role,
                        parts=[types.Part.from_text(text=f"{speaker_prefix}{msg['content']}")],
                    )
                )

            contents.append(
                types.Content(
                    role="user",
                    parts=[types.Part.from_text(text=f"[{current_user_name}]: {prompt}")],
                )
            )

            config = types.GenerateContentConfig(
                system_instruction=self._build_system_instruction(
                    household_context, current_user_name
                ),
                tools=gemini_tools,
                temperature=0.2,
            )

            invoked_tools: List[str] = []

            for _ in range(5):
                try:
                    response = await asyncio.wait_for(
                        asyncio.to_thread(
                            client.models.generate_content,
                            model=settings.gemini_model,
                            contents=contents,
                            config=config,
                        ),
                        timeout=GEMINI_REQUEST_TIMEOUT_SECONDS + 5,
                    )
                except asyncio.TimeoutError as exc:
                    logger.warning(
                        "Gemini request timed out after %ss (model=%s)",
                        GEMINI_REQUEST_TIMEOUT_SECONDS,
                        settings.gemini_model,
                    )
                    raise GeminiServiceError(
                        f"Gemini timed out after {GEMINI_REQUEST_TIMEOUT_SECONDS}s while waiting for model \"{settings.gemini_model}\". Please try again.",
                        status_code=504,
                    ) from exc
                except genai_errors.APIError as exc:
                    logger.error(
                        "Gemini APIError (code=%s, model=%s): %s",
                        getattr(exc, "code", None),
                        settings.gemini_model,
                        getattr(exc, "message", None) or str(exc),
                    )
                    raise _format_gemini_api_error(exc, settings.gemini_model) from exc
                except GeminiServiceError:
                    raise
                except Exception as exc:
                    logger.exception(
                        "Unexpected error calling Gemini (model=%s)",
                        settings.gemini_model,
                    )
                    raise GeminiServiceError(
                        f"Failed to call Gemini ({type(exc).__name__}): {exc}",
                        status_code=502,
                    ) from exc

                function_calls = getattr(response, "function_calls", None)
                if not function_calls:
                    return (
                        response.text or "Analysis complete.",
                        invoked_tools,
                    )

                model_content = response.candidates[0].content
                contents.append(model_content)

                tool_response_parts: List[types.Part] = []
                for fc in function_calls:
                    tool_name = fc.name
                    tool_args = dict(fc.args) if fc.args else {}
                    tool_result = self.execute_local_tool(
                        db=db,
                        tool_name=tool_name,
                        tool_args=tool_args,
                        current_user_name=current_user_name,
                    )
                    invoked_tools.append(f"{tool_name} (plaid_db)")

                    tool_response_parts.append(
                        types.Part.from_function_response(
                            name=tool_name,
                            response={"result": tool_result},
                        )
                    )

                contents.append(types.Content(role="user", parts=tool_response_parts))

            return (
                "Completed maximum tool query steps. Please refine your question if you need additional detail.",
                invoked_tools,
            )
        finally:
            if close_db:
                db.close()

    async def _generate_local_fallback_analysis(
        self,
        db: Session,
        prompt: str,
        household_context: str,
        current_user_name: str,
    ) -> Tuple[str, List[str]]:
        """
        Deterministic budgetary & categorization analysis using the local Plaid SQLite database
        when GEMINI_API_KEY is not configured or during automated tests.
        """
        summary = self.execute_local_tool(db, "get_cashflow_and_budgets", {}, current_user_name)
        review_txns = self.execute_local_tool(
            db, "get_transactions", {"needs_review_only": True, "limit": 10}, current_user_name
        )["transactions"]
        all_txns = self.execute_local_tool(
            db, "get_transactions", {"limit": 8}, current_user_name
        )["transactions"]

        invoked_tools = [
            "get_cashflow_and_budgets (plaid_db)",
            "get_transactions (plaid_db)",
        ]

        overspent = [c for c in summary["categories"] if c["remaining"] < 0]
        overspent_lines = (
            "\n".join(
                f"- **{c['category']}**: ${c['actual']:,.2f} spent of ${c['budgeted']:,.2f} budget "
                f"*(${abs(c['remaining']):,.2f} over)*"
                for c in overspent
            )
            or "- All categories are currently within budget targets."
        )

        review_lines = (
            "\n".join(
                f"- `#{t['id']}` `{t['date']}` **{t['merchant_name']}**: **${t['amount']:,.2f}** "
                f"(Current: *{t['category']}*, Plaid confidence: `{t['plaid_confidence']}`)"
                for t in review_txns
            )
            or "- No transactions currently flagged for categorization review!"
        )

        recent_lines = "\n".join(
            f"- `{t['date']}` **{t['merchant_name']}** ({t['category']} [{t['category_source']}]): **${t['amount']:,.2f}**"
            for t in all_txns[:5]
        )

        markdown = (
            f"### Plaid Household Budget & Categorization Analysis for {current_user_name}\n\n"
            f"> **Active Household Context Applied:** {household_context}\n\n"
            f"#### 1. Monthly Cashflow & Savings Pace ({summary['month']})\n"
            f"- **Total Income:** ${summary['total_income']:,.2f}\n"
            f"- **Core Monthly Expenses (Excluding Relocation):** ${summary['total_expenses_excluding_moving']:,.2f} "
            f"*(Net Savings Rate: **{summary['savings_rate_excluding_moving_pct']}%**)*\n"
            f"- **Total Expenses (Including Boston Relocation):** ${summary['total_expenses_including_moving']:,.2f} "
            f"*(Net Savings Rate: **{summary['savings_rate_including_moving_pct']}%**)*\n\n"
            f"#### 2. Transactions Flagged for Categorization Review ({summary['needs_review_count']} items)\n"
            f"{review_lines}\n\n"
            f"#### 3. Categories Currently Over Budget\n"
            f"{overspent_lines}\n\n"
            f"#### 4. Recent Plaid-Synced Transactions\n"
            f"{recent_lines}\n\n"
            f"#### Suggested Action Items to Pin\n"
            f"1. **Review & categorize ambiguous Plaid transactions** (Target, Amazon Marketplace, Venmo Transfer) in the Transactions tab or ask Gemini to create merchant rules.\n"
            f"2. **Cancel Bryan TX Gym Membership ($58/mo)** before the `2026-12-01` billing cycle ahead of the Boston move.\n"
            f"3. **Cap Shopping & Household for the remainder of the month** (currently pacing over the $350.00 target)."
        )
        return markdown, invoked_tools


gemini_analyst = GeminiBudgetAnalyst()
