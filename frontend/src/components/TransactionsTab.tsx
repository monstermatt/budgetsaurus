"use client";

import React, { useState } from "react";
import {
  BudgetCategory,
  MerchantRule,
  PlaidTransaction,
} from "@/lib/api";

interface TransactionsTabProps {
  transactions: PlaidTransaction[];
  categories: BudgetCategory[];
  rules: MerchantRule[];
  onUpdateTransaction: (
    txnId: number,
    payload: {
      category?: string;
      notes?: string;
      needs_review?: boolean;
      create_rule_for_merchant?: boolean;
    }
  ) => Promise<void>;
  onCreateRule: (merchantPattern: string, categoryName: string) => Promise<void>;
  onDeleteRule: (ruleId: number) => Promise<void>;
}

export function TransactionsTab({
  transactions,
  categories,
  rules,
  onUpdateTransaction,
  onCreateRule,
  onDeleteRule,
}: TransactionsTabProps) {
  const [onlyNeedsReview, setOnlyNeedsReview] = useState(false);
  const [categoryFilter, setCategoryFilter] = useState("");
  const [search, setSearch] = useState("");
  const [showRulesPanel, setShowRulesPanel] = useState(false);
  const [newRulePattern, setNewRulePattern] = useState("");
  const [newRuleCategory, setNewRuleCategory] = useState(
    categories[0]?.name || "Groceries"
  );
  const [editingNotesId, setEditingNotesId] = useState<number | null>(null);
  const [notesDraft, setNotesDraft] = useState("");

  const needsReviewCount = transactions.filter((t) => t.needs_review).length;

  const filtered = transactions.filter((t) => {
    if (onlyNeedsReview && !t.needs_review) return false;
    if (categoryFilter && t.category !== categoryFilter) return false;
    if (search.trim()) {
      const q = search.trim().toLowerCase();
      const match =
        t.merchant_name.toLowerCase().includes(q) ||
        t.name.toLowerCase().includes(q) ||
        t.category.toLowerCase().includes(q) ||
        (t.notes || "").toLowerCase().includes(q);
      if (!match) return false;
    }
    return true;
  });

  const handleSaveNewRule = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!newRulePattern.trim() || !newRuleCategory) return;
    await onCreateRule(newRulePattern.trim(), newRuleCategory);
    setNewRulePattern("");
  };

  return (
    <main className="flex-1 flex flex-col min-w-0 bg-slate-50 overflow-y-auto p-4 sm:p-6 space-y-4">
      {/* Top Filter & Status Bar */}
      <div className="flex flex-col lg:flex-row lg:items-center lg:justify-between gap-3 p-4 rounded-2xl border-2 border-slate-300 bg-white shadow-sm">
        <div className="flex flex-wrap items-center gap-2.5">
          <button
            onClick={() => setOnlyNeedsReview(false)}
            className={`min-h-[42px] text-sm px-4 py-2 rounded-xl font-bold transition ${
              !onlyNeedsReview
                ? "bg-emerald-800 text-white shadow-sm"
                : "bg-slate-100 text-slate-800 hover:bg-slate-200 border border-slate-300"
            }`}
          >
            All Synced ({transactions.length})
          </button>

          <button
            onClick={() => setOnlyNeedsReview(true)}
            className={`min-h-[42px] text-sm px-4 py-2 rounded-xl font-bold transition ${
              onlyNeedsReview
                ? "bg-amber-600 text-white shadow-sm"
                : "bg-amber-100 text-amber-950 hover:bg-amber-200 border-2 border-amber-500"
            }`}
          >
            Needs Review ({needsReviewCount})
          </button>

          <select
            value={categoryFilter}
            onChange={(e) => setCategoryFilter(e.target.value)}
            aria-label="Filter by household category"
            className="min-h-[42px] text-sm bg-white border-2 border-slate-300 rounded-xl px-3 py-2 text-slate-900 font-medium"
          >
            <option value="">All Categories</option>
            {categories.map((c) => (
              <option key={c.id} value={c.name}>
                {c.name}
              </option>
            ))}
          </select>

          <input
            type="text"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Search merchant, description, notes..."
            className="min-h-[42px] text-sm bg-white border-2 border-slate-300 rounded-xl px-3.5 py-2 text-slate-900 placeholder-slate-500 w-full sm:w-64"
          />
        </div>

        <button
          onClick={() => setShowRulesPanel((prev) => !prev)}
          className="min-h-[42px] text-sm px-4 py-2 rounded-xl bg-indigo-100 hover:bg-indigo-200 text-indigo-950 border-2 border-indigo-400 font-bold transition"
        >
          {showRulesPanel
            ? "Hide Merchant Rules"
            : `Merchant Auto-Rules (${rules.length})`}
        </button>
      </div>

      {/* Collapsible Merchant Rules Drawer */}
      {showRulesPanel && (
        <div className="p-4 sm:p-5 rounded-2xl border-2 border-indigo-400 bg-white space-y-4 shadow-sm">
          <div className="flex flex-col lg:flex-row lg:items-center lg:justify-between gap-3">
            <div>
              <h3 className="text-sm font-bold uppercase tracking-wider text-indigo-950">
                Merchant Categorization Rules
              </h3>
              <p className="text-sm text-slate-700">
                Matching transactions are automatically categorized on Plaid sync
                and marked verified.
              </p>
            </div>
            <form
              onSubmit={handleSaveNewRule}
              className="flex flex-wrap items-center gap-2"
            >
              <input
                type="text"
                value={newRulePattern}
                onChange={(e) => setNewRulePattern(e.target.value)}
                placeholder="Merchant keyword (e.g. Target)"
                className="min-h-[42px] text-sm bg-white border-2 border-slate-300 rounded-xl px-3 py-2 text-slate-900"
              />
              <select
                value={newRuleCategory}
                onChange={(e) => setNewRuleCategory(e.target.value)}
                className="min-h-[42px] text-sm bg-white border-2 border-slate-300 rounded-xl px-3 py-2 text-slate-900 font-medium"
              >
                {categories.map((c) => (
                  <option key={c.id} value={c.name}>
                    {c.name}
                  </option>
                ))}
              </select>
              <button
                type="submit"
                className="min-h-[42px] text-sm px-4 py-2 rounded-xl bg-indigo-800 hover:bg-indigo-900 text-white font-bold"
              >
                + Save &amp; Apply Rule
              </button>
            </form>
          </div>

          <div className="flex flex-wrap gap-2.5">
            {rules.map((r) => (
              <div
                key={r.id}
                className="flex items-center gap-2 text-sm px-3 py-1.5 rounded-lg bg-slate-100 border-2 border-slate-300 text-slate-900"
              >
                <span className="font-mono font-bold text-indigo-950">
                  &ldquo;{r.merchant_pattern}&rdquo;
                </span>
                <span className="text-slate-600">&rarr;</span>
                <span className="text-emerald-900 font-bold">
                  {r.category_name}
                </span>
                <button
                  onClick={() => onDeleteRule(r.id)}
                  className="text-rose-800 hover:text-rose-950 font-bold ml-1 px-1"
                  title="Delete rule"
                >
                  &times;
                </button>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* MOBILE / TABLET CARD VIEW (< lg) */}
      <div className="lg:hidden space-y-3">
        {filtered.map((t) => {
          const isInflow = t.amount < 0;
          return (
            <div
              key={t.id}
              className={`p-4 rounded-2xl border-2 shadow-sm space-y-3 ${
                t.needs_review
                  ? "bg-amber-50/70 border-amber-400"
                  : "bg-white border-slate-300"
              }`}
            >
              <div className="flex items-start justify-between gap-2">
                <div>
                  <div className="text-base font-bold text-slate-900">
                    {t.merchant_name}
                  </div>
                  <div className="text-xs font-mono text-slate-600 mt-0.5">
                    {t.date} &bull; {t.account_name}
                  </div>
                  <div className="text-xs font-mono text-slate-600">
                    {t.name}
                  </div>
                </div>
                <div
                  className={`text-lg font-mono font-bold tabular-nums ${
                    isInflow ? "text-emerald-800" : "text-slate-900"
                  }`}
                >
                  {isInflow
                    ? `+$${Math.abs(t.amount).toFixed(2)}`
                    : `$${t.amount.toFixed(2)}`}
                </div>
              </div>

              <div className="flex flex-col sm:flex-row sm:items-center gap-2 pt-2 border-t border-slate-200">
                <label className="text-xs font-bold uppercase text-slate-700">
                  Category:
                </label>
                <select
                  value={t.category}
                  onChange={(e) =>
                    onUpdateTransaction(t.id, {
                      category: e.target.value,
                      needs_review: false,
                    })
                  }
                  className="min-h-[42px] flex-1 text-sm bg-white border-2 border-slate-400 rounded-xl px-3 py-2 text-slate-900 font-bold"
                >
                  {categories.map((c) => (
                    <option key={c.id} value={c.name}>
                      {c.name}
                    </option>
                  ))}
                </select>
              </div>

              <div className="flex flex-wrap items-center justify-between gap-2 pt-1">
                <div className="flex flex-wrap items-center gap-2">
                  {t.needs_review ? (
                    <button
                      onClick={() =>
                        onUpdateTransaction(t.id, { needs_review: false })
                      }
                      className="min-h-[40px] text-xs font-bold px-3.5 py-1.5 rounded-lg bg-amber-200 hover:bg-emerald-200 text-amber-950 border-2 border-amber-600 transition"
                    >
                      Approve Category
                    </button>
                  ) : (
                    <span className="text-xs font-bold text-emerald-900 bg-emerald-100 px-2.5 py-1 rounded-md border border-emerald-400">
                      &#10003; Verified ({t.category_source})
                    </span>
                  )}

                  <button
                    onClick={() =>
                      onUpdateTransaction(t.id, {
                        category: t.category,
                        needs_review: false,
                        create_rule_for_merchant: true,
                      })
                    }
                    className="min-h-[40px] text-xs font-bold px-3 py-1.5 rounded-lg bg-slate-100 hover:bg-indigo-100 text-slate-900 border-2 border-slate-300 transition"
                  >
                    + Always Rule
                  </button>
                </div>
              </div>
            </div>
          );
        })}
      </div>

      {/* DESKTOP TABLE VIEW (lg+) */}
      <div className="hidden lg:block rounded-2xl border-2 border-slate-300 bg-white overflow-x-auto shadow-sm">
        <table className="w-full text-left border-collapse">
          <thead>
            <tr className="border-b-2 border-slate-300 text-xs font-bold uppercase tracking-wider text-slate-800 bg-slate-100">
              <th className="py-3.5 px-4">Date</th>
              <th className="py-3.5 px-4">Merchant / Plaid Description</th>
              <th className="py-3.5 px-4">Account</th>
              <th className="py-3.5 px-4 text-right">Amount</th>
              <th className="py-3.5 px-4">Plaid Signal</th>
              <th className="py-3.5 px-4">Household Category</th>
              <th className="py-3.5 px-4">Status / Rule Action</th>
              <th className="py-3.5 px-4">Notes</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-200 text-sm">
            {filtered.map((t) => {
              const isInflow = t.amount < 0;
              return (
                <tr
                  key={t.id}
                  className={`hover:bg-slate-50 transition ${
                    t.needs_review ? "bg-amber-50/70" : ""
                  }`}
                >
                  <td className="py-3.5 px-4 font-mono text-slate-800 whitespace-nowrap font-medium">
                    {t.date}
                  </td>
                  <td className="py-3.5 px-4">
                    <div className="font-bold text-slate-900 text-base">
                      {t.merchant_name}
                    </div>
                    <div className="text-xs text-slate-600 font-mono">
                      {t.name}
                    </div>
                  </td>
                  <td className="py-3.5 px-4 text-slate-800 font-medium whitespace-nowrap">
                    {t.account_name}
                  </td>
                  <td
                    className={`py-3.5 px-4 text-right font-mono text-base font-bold tabular-nums whitespace-nowrap ${
                      isInflow ? "text-emerald-800" : "text-slate-900"
                    }`}
                  >
                    {isInflow
                      ? `+$${Math.abs(t.amount).toFixed(2)}`
                      : `$${t.amount.toFixed(2)}`}
                  </td>
                  <td className="py-3.5 px-4">
                    <div className="text-xs font-medium text-slate-700">
                      {t.plaid_primary_category || "UNCLASSIFIED"}
                    </div>
                    <span
                      className={`inline-block text-xs px-2 py-0.5 rounded font-mono font-semibold mt-0.5 ${
                        t.plaid_confidence === "VERY_HIGH" ||
                        t.plaid_confidence === "HIGH"
                          ? "bg-slate-200 text-slate-800"
                          : "bg-amber-200 text-amber-950 border border-amber-500"
                      }`}
                    >
                      conf: {t.plaid_confidence || "LOW"}
                    </span>
                  </td>
                  <td className="py-3.5 px-4">
                    <div className="flex items-center gap-2">
                      <select
                        value={t.category}
                        onChange={(e) =>
                          onUpdateTransaction(t.id, {
                            category: e.target.value,
                            needs_review: false,
                          })
                        }
                        className="min-h-[40px] text-sm bg-white border-2 border-slate-400 rounded-lg px-2.5 py-1.5 text-slate-900 font-bold focus:border-emerald-700"
                      >
                        {categories.map((c) => (
                          <option key={c.id} value={c.name}>
                            {c.name}
                          </option>
                        ))}
                      </select>
                      <span className="text-xs px-2 py-0.5 rounded bg-slate-200 text-slate-800 font-mono font-semibold">
                        {t.category_source}
                      </span>
                    </div>
                  </td>
                  <td className="py-3.5 px-4 whitespace-nowrap">
                    <div className="flex items-center gap-2">
                      {t.needs_review ? (
                        <button
                          onClick={() =>
                            onUpdateTransaction(t.id, { needs_review: false })
                          }
                          className="min-h-[38px] text-xs font-bold px-3 py-1 rounded-lg bg-amber-200 hover:bg-emerald-200 text-amber-950 hover:text-emerald-950 border-2 border-amber-500 transition"
                          title="Confirm category is accurate"
                        >
                          Approve
                        </button>
                      ) : (
                        <span className="text-xs font-bold text-emerald-900">
                          &#10003; Verified
                        </span>
                      )}

                      <button
                        onClick={() =>
                          onUpdateTransaction(t.id, {
                            category: t.category,
                            needs_review: false,
                            create_rule_for_merchant: true,
                          })
                        }
                        className="min-h-[38px] text-xs font-semibold px-2.5 py-1 rounded-lg bg-slate-100 hover:bg-indigo-100 text-slate-900 hover:text-indigo-950 border border-slate-400 transition"
                        title={`Always categorize "${t.merchant_name}" as "${t.category}"`}
                      >
                        + Always Rule
                      </button>
                    </div>
                  </td>
                  <td className="py-3.5 px-4">
                    {editingNotesId === t.id ? (
                      <div className="flex items-center gap-1.5">
                        <input
                          type="text"
                          value={notesDraft}
                          onChange={(e) => setNotesDraft(e.target.value)}
                          className="min-h-[38px] text-sm bg-white border-2 border-slate-400 rounded-lg px-2.5 py-1 text-slate-900 w-40"
                        />
                        <button
                          onClick={async () => {
                            await onUpdateTransaction(t.id, {
                              notes: notesDraft,
                            });
                            setEditingNotesId(null);
                          }}
                          className="min-h-[38px] text-xs font-bold px-3 py-1 rounded-lg bg-emerald-800 text-white"
                        >
                          Save
                        </button>
                      </div>
                    ) : (
                      <button
                        onClick={() => {
                          setEditingNotesId(t.id);
                          setNotesDraft(t.notes || "");
                        }}
                        className="text-left text-sm text-slate-700 hover:text-slate-950 font-medium underline decoration-dotted truncate max-w-[180px]"
                      >
                        {t.notes ? t.notes : "+ Add note"}
                      </button>
                    )}
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
    </main>
  );
}
