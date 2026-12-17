from fastapi.testclient import TestClient

from app.config import decrypt_access_token, encrypt_access_token, settings
from app.database import SessionLocal, init_db
from app.gemini_service import gemini_analyst
from app.main import app

# Configure deterministic test environment
TEST_API_SECRET = "test-shared-secret-key-for-proxy-auth"
settings.gemini_api_key = ""
settings.plaid_client_id = ""
settings.plaid_secret = ""
settings.shared_api_secret = TEST_API_SECRET
settings.auto_seed_demo_data = True
settings.allowed_emails = [
    "m.thompson06@gmail.com",
    "matt@matthewgurrola.com",
    "spouse@example.com",
]
init_db()

client = TestClient(app)

HEADERS_MATT = {
    "X-User-Email": "m.thompson06@gmail.com",
    "X-User-Name": "Matt",
    "X-API-Secret": TEST_API_SECRET,
}
HEADERS_SPOUSE = {
    "X-User-Email": "spouse@example.com",
    "X-User-Name": "Spouse",
    "X-API-Secret": TEST_API_SECRET,
}
HEADERS_UNAUTHORIZED_EMAIL = {
    "X-User-Email": "stranger@example.com",
    "X-User-Name": "Stranger",
    "X-API-Secret": TEST_API_SECRET,
}
HEADERS_INVALID_SECRET = {
    "X-User-Email": "m.thompson06@gmail.com",
    "X-User-Name": "Matt",
    "X-API-Secret": "wrong-secret",
}


def test_access_token_encryption_roundtrip() -> None:
    raw_token = "access-production-89a7b6c5-d4e3-4f2a-9b1c-0123456789ab"
    encrypted = encrypt_access_token(raw_token)
    assert encrypted.startswith("enc:v1:")
    assert raw_token not in encrypted
    decrypted = decrypt_access_token(encrypted)
    assert decrypted == raw_token


def test_shared_secret_and_household_allowlist_enforcement() -> None:
    # Missing or wrong X-API-Secret is rejected with 401
    res_bad_secret = client.get("/api/threads", headers=HEADERS_INVALID_SECRET)
    assert res_bad_secret.status_code == 401

    # Valid X-API-Secret but non-allowlisted email is rejected with 403
    res_bad_email = client.get("/api/threads", headers=HEADERS_UNAUTHORIZED_EMAIL)
    assert res_bad_email.status_code == 403


def test_plaid_sync_seed_and_purge_workflow() -> None:
    # 1. Seed sample data explicitly
    seed_res = client.post("/api/plaid/seed-sandbox", headers=HEADERS_MATT)
    assert seed_res.status_code == 200

    items_res = client.get("/api/plaid/items", headers=HEADERS_MATT)
    assert items_res.status_code == 200
    assert len(items_res.json()) >= 1

    # 2. Purge demo data and verify clean state
    settings.auto_seed_demo_data = False
    purge_res = client.post("/api/plaid/purge-demo", headers=HEADERS_MATT)
    assert purge_res.status_code == 200
    assert purge_res.json()["status"] == "purged_demo_data"

    txns_after_purge = client.get("/api/transactions", headers=HEADERS_MATT)
    assert txns_after_purge.status_code == 200
    assert len(txns_after_purge.json()) == 0

    # 3. Re-seed for downstream tests
    reseed_res = client.post("/api/plaid/seed-sandbox", headers=HEADERS_MATT)
    assert reseed_res.status_code == 200
    txns_res = client.get("/api/transactions", headers=HEADERS_MATT)
    assert len(txns_res.json()) >= 10


def test_transaction_categorization_and_merchant_rules() -> None:
    txns_res = client.get("/api/transactions", headers=HEADERS_MATT)
    assert txns_res.status_code == 200
    txns = txns_res.json()
    target_txn = next((t for t in txns if "Target" in t["merchant_name"]), txns[0])

    patch_res = client.patch(
        f"/api/transactions/{target_txn['id']}",
        json={
            "category": "Shopping & Household",
            "notes": "Verified household run",
            "needs_review": False,
            "create_rule_for_merchant": True,
        },
        headers=HEADERS_SPOUSE,
    )
    assert patch_res.status_code == 200
    updated = patch_res.json()
    assert updated["category"] == "Shopping & Household"
    assert updated["needs_review"] is False
    assert updated["notes"] == "Verified household run"
    assert updated["updated_by"] == "Spouse"

    rules_res = client.get("/api/rules", headers=HEADERS_MATT)
    assert rules_res.status_code == 200
    rules = rules_res.json()
    assert any(
        target_txn["merchant_name"].lower() in r["merchant_pattern"].lower()
        for r in rules
    )


def test_monthly_cashflow_budgets_and_backups() -> None:
    cashflow_res = client.get("/api/cashflow", headers=HEADERS_MATT)
    assert cashflow_res.status_code == 200
    cf = cashflow_res.json()
    assert cf["total_income"] > 0
    assert cf["total_expenses_including_moving"] > cf["total_expenses_excluding_moving"]
    assert len(cf["categories"]) >= 5

    # Verify JSON backup and CSV export endpoints
    backup_res = client.get("/api/export/backup", headers=HEADERS_MATT)
    assert backup_res.status_code == 200
    assert "transactions" in backup_res.json()
    assert "categories" in backup_res.json()

    csv_res = client.get("/api/export/transactions.csv", headers=HEADERS_MATT)
    assert csv_res.status_code == 200
    assert "text/csv" in csv_res.headers["content-type"]
    assert "merchant_name" in csv_res.text

    with SessionLocal() as db:
        budget_tool_res = gemini_analyst.execute_local_tool(
            db,
            "set_category_budget",
            {"category_name": "Groceries", "monthly_budget": 900.0},
            current_user_name="Matt",
        )
        assert budget_tool_res["status"] == "budget_updated"
        assert budget_tool_res["monthly_budget"] == 900.0


def test_shared_thread_and_pinned_action_workflow() -> None:
    create_res = client.post(
        "/api/threads",
        json={"title": "Nov 2026 Plaid Categorization Check-In"},
        headers=HEADERS_MATT,
    )
    assert create_res.status_code == 201
    thread_id = create_res.json()["id"]

    msg_res = client.post(
        f"/api/threads/{thread_id}/messages",
        json={
            "prompt": "Triage our Needs-Review Plaid transactions",
            "preset_id": "triage_categories",
        },
        headers=HEADERS_MATT,
    )
    assert msg_res.status_code == 200
    turn_data = msg_res.json()
    assert turn_data["user_message"]["author_name"] == "Matt"
    assert turn_data["assistant_message"]["role"] == "assistant"
    assert len(turn_data["assistant_message"]["tool_calls"]) > 0

    thread_view = client.get(f"/api/threads/{thread_id}", headers=HEADERS_SPOUSE)
    assert thread_view.status_code == 200
    assert len(thread_view.json()["messages"]) == 2

    pin_res = client.post(
        "/api/pins",
        json={
            "title": "Cancel Bryan TX Gym Membership ($58/mo) before Dec 1",
            "notes": "From Nov 2026 Check-In",
            "source_message_id": turn_data["assistant_message"]["id"],
        },
        headers=HEADERS_SPOUSE,
    )
    assert pin_res.status_code == 201
    pin_id = pin_res.json()["id"]
    assert pin_res.json()["created_by_name"] == "Spouse"

    done_res = client.patch(
        f"/api/pins/{pin_id}",
        json={"status": "done"},
        headers=HEADERS_MATT,
    )
    assert done_res.status_code == 200
    assert done_res.json()["status"] == "done"
    assert done_res.json()["completed_by_name"] == "Matt"


def test_plaid_link_token_days_requested_and_https_guard(monkeypatch) -> None:
    from app.plaid_service import PlaidApiError, plaid_service

    captured: list[tuple[str, dict]] = []

    async def fake_plaid_post(endpoint: str, payload: dict) -> dict:
        captured.append((endpoint, payload))
        return {"link_token": "link-production-mock-123"}

    monkeypatch.setattr(plaid_service, "_plaid_post", fake_plaid_post)
    monkeypatch.setattr(settings, "plaid_client_id", "mock-client-id")
    monkeypatch.setattr(settings, "plaid_secret", "mock-secret")
    monkeypatch.setattr(settings, "plaid_env", "production")
    monkeypatch.setattr(settings, "plaid_days_requested", 730)

    # 1. Non-HTTPS redirect_uri in production should fail fast with clear 400 error
    monkeypatch.setattr(settings, "plaid_redirect_uri", "http://localhost:3000/plaid-oauth")
    bad_res = client.post("/api/plaid/link-token", json={}, headers=HEADERS_MATT)
    assert bad_res.status_code == 400
    assert "https://" in bad_res.json()["detail"]

    # 2. Valid HTTPS redirect_uri passes transactions.days_requested=730
    monkeypatch.setattr(settings, "plaid_redirect_uri", "https://budget.example.com/plaid-oauth")
    ok_res = client.post("/api/plaid/link-token", json={}, headers=HEADERS_MATT)
    assert ok_res.status_code == 200
    body = ok_res.json()
    assert body["link_token"] == "link-production-mock-123"
    assert body["mode"] == "create"
    assert captured[-1][0] == "/link/token/create"
    assert captured[-1][1]["transactions"] == {"days_requested": 730}
    assert captured[-1][1]["redirect_uri"] == "https://budget.example.com/plaid-oauth"
    sent_uid = captured[-1][1]["user"]["client_user_id"]
    assert sent_uid.startswith("hh-") and "@" not in sent_uid

    # 3. Verify /api/plaid/status exposes configuration readiness
    status_res = client.get("/api/plaid/status", headers=HEADERS_MATT)
    assert status_res.status_code == 200
    st = status_res.json()
    assert st["plaid_configured"] is True
    assert st["redirect_uri_configured"] is True
    assert st["days_requested"] == 730


def test_plaid_exchange_product_not_ready_and_resilient_sync(monkeypatch) -> None:
    from app.database import PlaidItem
    from app.plaid_service import PlaidApiError, plaid_service

    # Prevent real background timer from firing after test teardown
    monkeypatch.setattr(plaid_service, "schedule_delayed_item_sync", lambda *a, **kw: None)
    monkeypatch.setattr(settings, "plaid_client_id", "mock-client-id")
    monkeypatch.setattr(settings, "plaid_secret", "mock-secret")
    monkeypatch.setattr(settings, "plaid_env", "production")

    async def fake_plaid_post_not_ready(endpoint: str, payload: dict) -> dict:
        if endpoint == "/item/public_token/exchange":
            return {"access_token": "access-prod-new-item", "item_id": "item_live_test_1"}
        if endpoint == "/accounts/get":
            return {"accounts": []}
        if endpoint == "/transactions/sync":
            raise PlaidApiError(
                400,
                "/transactions/sync",
                error_code="PRODUCT_NOT_READY",
                error_message="the requested product is not yet ready",
            )
        return {}

    monkeypatch.setattr(plaid_service, "_plaid_post", fake_plaid_post_not_ready)
    exch_res = client.post(
        "/api/plaid/exchange-token",
        json={
            "public_token": "public-production-abc",
            "institution_id": "ins_56",
            "institution_name": "Chase",
        },
        headers=HEADERS_MATT,
    )
    assert exch_res.status_code == 200
    assert exch_res.json()["sync_summary"]["pending_initial_history"] is True

    # Simulate ITEM_LOGIN_REQUIRED on sync_all_items -> item gets flagged needs_reauth without crashing sync
    async def fake_plaid_post_login_required(endpoint: str, payload: dict) -> dict:
        raise PlaidApiError(
            400,
            endpoint,
            error_code="ITEM_LOGIN_REQUIRED",
            error_message="the login details of this item have changed",
            display_message="Please re-enter your Chase credentials.",
        )

    monkeypatch.setattr(plaid_service, "_plaid_post", fake_plaid_post_login_required)
    sync_res = client.post("/api/plaid/sync", headers=HEADERS_MATT)
    assert sync_res.status_code == 200
    sync_body = sync_res.json()
    assert sync_body["status"] == "synced_with_errors"
    assert sync_body["items_failed"] >= 1
    assert any(e["needs_reauth"] for e in sync_body["errors"])

    items_res = client.get("/api/plaid/items", headers=HEADERS_MATT)
    chase_item = next(i for i in items_res.json() if i["item_id"] == "item_live_test_1")
    assert chase_item["needs_reauth"] is True
    assert "Chase" in (chase_item["last_error"] or "")

    # Clean up the synthetic live item
    with SessionLocal() as db:
        db.query(PlaidItem).filter(PlaidItem.item_id == "item_live_test_1").delete()
        db.commit()
