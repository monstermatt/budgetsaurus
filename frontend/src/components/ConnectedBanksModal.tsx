"use client";

import React, { useState } from "react";
import { PlaidConfigStatus, PlaidItemSummary } from "@/lib/api";

export interface ModalFeedback {
  type: "success" | "error" | "info";
  text: string;
}

interface ConnectedBanksModalProps {
  items: PlaidItemSummary[];
  plaidStatus: PlaidConfigStatus | null;
  feedback: ModalFeedback | null;
  onDismissFeedback: () => void;
  onClose: () => void;
  onConnectNewBank: () => Promise<void>;
  onReauthBank: (itemDbId: number) => Promise<void>;
  onUnlinkBank: (itemDbId: number) => Promise<void>;
  onPurgeDemoData: () => Promise<void>;
  onSeedDemoData: () => Promise<void>;
  onSyncAll: () => Promise<void>;
}

export function ConnectedBanksModal({
  items,
  plaidStatus,
  feedback,
  onDismissFeedback,
  onClose,
  onConnectNewBank,
  onReauthBank,
  onUnlinkBank,
  onPurgeDemoData,
  onSeedDemoData,
  onSyncAll,
}: ConnectedBanksModalProps) {
  const [busyId, setBusyId] = useState<string | null>(null);

  const hasDemoItems = items.some((i) => i.is_demo);
  const plaidReady = plaidStatus?.plaid_configured ?? false;
  const plaidEnv = plaidStatus?.plaid_env || "production";
  const redirectReady = plaidStatus?.redirect_uri_configured ?? false;

  const runAction = async (key: string, fn: () => Promise<void>) => {
    setBusyId(key);
    try {
      await fn();
    } finally {
      setBusyId(null);
    }
  };

  return (
    <div className="fixed inset-0 z-50 bg-slate-900/60 backdrop-blur-sm flex items-center justify-center p-4">
      <div className="bg-white border-2 border-slate-300 rounded-2xl max-w-3xl w-full max-h-[90vh] overflow-y-auto p-5 sm:p-6 space-y-6 shadow-xl">
        <div className="flex items-center justify-between border-b-2 border-slate-200 pb-3.5">
          <div>
            <h2 className="text-xl font-bold text-slate-900">
              Connected Plaid Banks &amp; Household Data Backups
            </h2>
            <p className="text-sm text-slate-700">
              Manage live Plaid bank connections, purge sample data, or download
              backups of your SQLite database.
            </p>
          </div>
          <button
            onClick={onClose}
            className="min-h-[40px] text-sm font-bold px-3.5 py-1.5 rounded-lg bg-slate-100 text-slate-900 hover:bg-slate-200 border border-slate-300"
          >
            Close
          </button>
        </div>

        {/* Inline Feedback Banner (visible above modal backdrop) */}
        {feedback && (
          <div
            role="alert"
            className={`p-3.5 rounded-xl border-2 text-sm font-semibold flex items-start justify-between gap-3 ${
              feedback.type === "error"
                ? "bg-rose-50 border-rose-400 text-rose-950"
                : feedback.type === "success"
                ? "bg-emerald-50 border-emerald-400 text-emerald-950"
                : "bg-amber-50 border-amber-400 text-amber-950"
            }`}
          >
            <span>{feedback.text}</span>
            <button
              type="button"
              onClick={onDismissFeedback}
              className="text-xs font-bold px-2 py-0.5 rounded border border-current/30 hover:bg-black/5 shrink-0"
            >
              Dismiss
            </button>
          </div>
        )}

        {/* Section 1: Connect & Sync Controls */}
        <div className="flex flex-wrap items-center justify-between gap-3 p-4 rounded-xl border-2 border-emerald-400 bg-emerald-50/70">
          <div className="space-y-1">
            <div className="flex flex-wrap items-center gap-2">
              <h3 className="text-base font-bold text-emerald-950">
                Link a Live Bank or Credit Card via Plaid
              </h3>
              {plaidStatus && (
                <span
                  className={`text-xs font-bold px-2.5 py-0.5 rounded-full border ${
                    plaidReady
                      ? "bg-emerald-100 text-emerald-950 border-emerald-500"
                      : "bg-amber-100 text-amber-950 border-amber-500"
                  }`}
                >
                  {plaidReady
                    ? `Plaid ${plaidEnv} ready`
                    : "Plaid credentials missing in .env"}
                </span>
              )}
            </div>
            <p className="text-xs font-medium text-emerald-900">
              Access tokens are encrypted at rest in SQLite using your
              SHARED_API_SECRET.
              {plaidReady && !redirectReady && plaidEnv === "production" && (
                <span className="block text-amber-900 mt-0.5">
                  Note: PLAID_REDIRECT_URI is not set yet — required for OAuth
                  banks (Chase, BoA, Capital One, Fidelity, etc.).
                </span>
              )}
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <button
              type="button"
              disabled={busyId !== null}
              onClick={() => runAction("connect", onConnectNewBank)}
              className="min-h-[44px] text-sm font-bold px-4 py-2 rounded-xl bg-emerald-800 hover:bg-emerald-900 text-white shadow-sm disabled:opacity-50"
            >
              {busyId === "connect"
                ? "Opening Plaid Link..."
                : "+ Launch Plaid Link"}
            </button>
            <button
              type="button"
              disabled={busyId !== null}
              onClick={() => runAction("sync", onSyncAll)}
              className="min-h-[44px] text-sm font-bold px-4 py-2 rounded-xl bg-white hover:bg-emerald-100 text-emerald-950 border-2 border-emerald-700 disabled:opacity-50"
            >
              {busyId === "sync" ? "Syncing..." : "Sync All Banks"}
            </button>
          </div>
        </div>

        {/* Section 2: Currently Linked Institutions */}
        <div className="space-y-3">
          <h3 className="text-sm font-bold uppercase tracking-wider text-slate-800">
            Linked Institutions ({items.length})
          </h3>

          {items.length === 0 ? (
            <div className="p-5 rounded-xl border-2 border-dashed border-slate-300 bg-slate-50 text-center space-y-2">
              <p className="text-base font-bold text-slate-900">
                No bank institutions linked yet.
              </p>
              <p className="text-sm text-slate-700">
                Click <strong>+ Launch Plaid Link</strong> above to connect your
                real bank accounts (or load sample data below to test).
              </p>
            </div>
          ) : (
            <div className="space-y-2.5">
              {items.map((item) => (
                <div
                  key={item.id}
                  className="p-4 rounded-xl border-2 border-slate-300 bg-slate-50 flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3"
                >
                  <div>
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="text-base font-bold text-slate-900">
                        {item.institution_name}
                      </span>
                      <span
                        className={`text-xs font-bold px-2.5 py-0.5 rounded-full ${
                          item.is_demo
                            ? "bg-amber-200 text-amber-950 border border-amber-500"
                            : item.needs_reauth
                            ? "bg-rose-100 text-rose-950 border border-rose-500"
                            : "bg-emerald-100 text-emerald-950 border border-emerald-400"
                        }`}
                      >
                        {item.is_demo
                          ? "Sample / Demo Data"
                          : item.needs_reauth
                          ? "Login Expired — Re-auth Needed"
                          : "Live Plaid Item"}
                      </span>
                    </div>
                    {item.needs_reauth && item.last_error && (
                      <p className="text-xs font-semibold text-rose-800 mt-1">
                        {item.last_error}
                      </p>
                    )}
                    <div className="text-xs font-medium text-slate-700 mt-1">
                      {item.account_count} account(s) &bull;{" "}
                      {item.transaction_count} transaction(s) &bull; Linked by{" "}
                      {item.created_by_name}
                      {item.last_synced_at &&
                        ` • Last synced ${new Date(
                          item.last_synced_at
                        ).toLocaleString()}`}
                    </div>
                  </div>

                  <div className="flex flex-wrap items-center gap-2">
                    {!item.is_demo && (
                      <button
                        type="button"
                        disabled={busyId !== null}
                        onClick={() =>
                          runAction(`reauth-${item.id}`, () =>
                            onReauthBank(item.id)
                          )
                        }
                        className={`min-h-[38px] text-xs font-bold px-3 py-1.5 rounded-lg border-2 ${
                          item.needs_reauth
                            ? "bg-amber-300 hover:bg-amber-400 text-amber-950 border-amber-700"
                            : "bg-white hover:bg-slate-100 text-slate-900 border-slate-300"
                        }`}
                        title="Update login credentials in Plaid Link if your bank requires re-authentication"
                      >
                        {busyId === `reauth-${item.id}`
                          ? "Opening..."
                          : "Update Login"}
                      </button>
                    )}
                    <button
                      type="button"
                      disabled={busyId !== null}
                      onClick={() =>
                        runAction(`unlink-${item.id}`, () =>
                          onUnlinkBank(item.id)
                        )
                      }
                      className="min-h-[38px] text-xs font-bold px-3 py-1.5 rounded-lg bg-rose-100 hover:bg-rose-200 text-rose-950 border-2 border-rose-400"
                    >
                      {busyId === `unlink-${item.id}`
                        ? "Removing..."
                        : "Unlink & Remove"}
                    </button>
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>

        {/* Section 3: Sample Data Cleanup & Sandbox Seeding */}
        <div className="p-4 rounded-xl border-2 border-slate-300 bg-slate-50 flex flex-wrap items-center justify-between gap-3">
          <div>
            <h3 className="text-sm font-bold text-slate-900">
              Sample Data &amp; Sandbox Testing Controls
            </h3>
            <p className="text-xs text-slate-700">
              Purge sample transactions cleanly before connecting your real
              banks, or seed sandbox test data.
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <button
              type="button"
              disabled={busyId !== null}
              onClick={() => runAction("purge", onPurgeDemoData)}
              className={`min-h-[40px] text-xs font-bold px-3.5 py-2 rounded-lg border-2 transition ${
                hasDemoItems
                  ? "bg-amber-200 hover:bg-amber-300 text-amber-950 border-amber-600"
                  : "bg-white hover:bg-slate-100 text-slate-800 border-slate-300"
              }`}
            >
              {busyId === "purge"
                ? "Purging..."
                : "Purge All Sample / Demo Data"}
            </button>
            <button
              type="button"
              disabled={busyId !== null}
              onClick={() => runAction("seed", onSeedDemoData)}
              className="min-h-[40px] text-xs font-bold px-3.5 py-2 rounded-lg bg-white hover:bg-slate-100 text-slate-900 border-2 border-slate-300"
            >
              {busyId === "seed" ? "Loading..." : "Load Sandbox / Sample Data"}
            </button>
          </div>
        </div>

        {/* Section 4: EC2 Backups & CSV Export */}
        <div className="p-4 rounded-xl border-2 border-indigo-300 bg-indigo-50/60 flex flex-wrap items-center justify-between gap-3">
          <div>
            <h3 className="text-sm font-bold text-indigo-950">
              Household Database Backup &amp; CSV Export
            </h3>
            <p className="text-xs text-indigo-900">
              Download a full JSON snapshot of your categories, merchant rules,
              and transactions or export to Excel/CSV.
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <a
              href="/api/backend/export/transactions.csv"
              download="household_transactions.csv"
              className="min-h-[40px] inline-flex items-center text-xs font-bold px-3.5 py-2 rounded-lg bg-white hover:bg-indigo-100 text-indigo-950 border-2 border-indigo-400"
            >
              Export Transactions (.CSV)
            </a>
            <a
              href="/api/backend/export/backup"
              download="household_budget_backup.json"
              className="min-h-[40px] inline-flex items-center text-xs font-bold px-3.5 py-2 rounded-lg bg-indigo-800 hover:bg-indigo-900 text-white"
            >
              Download Full Backup (.JSON)
            </a>
          </div>
        </div>
      </div>
    </div>
  );
}
