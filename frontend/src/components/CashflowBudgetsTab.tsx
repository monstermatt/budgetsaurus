"use client";

import React, { useState } from "react";
import {
  BudgetCategory,
  CashflowAndBudgetSummary,
  PlaidAccount,
} from "@/lib/api";

interface CashflowBudgetsTabProps {
  cashflow: CashflowAndBudgetSummary | null;
  accounts: PlaidAccount[];
  categories: BudgetCategory[];
  onUpdateCategoryBudget: (
    categoryId: number,
    monthlyBudget: number
  ) => Promise<void>;
  onCreateCategory: (payload: {
    name: string;
    group_name: string;
    monthly_budget: number;
  }) => Promise<void>;
}

export function CashflowBudgetsTab({
  cashflow,
  accounts,
  categories,
  onUpdateCategoryBudget,
  onCreateCategory,
}: CashflowBudgetsTabProps) {
  const [editingCatName, setEditingCatName] = useState<string | null>(null);
  const [budgetDraft, setBudgetDraft] = useState<string>("");
  const [newCatName, setNewCatName] = useState("");
  const [newCatGroup, setNewCatGroup] = useState("Flexible");
  const [newCatBudget, setNewCatBudget] = useState("200");

  if (!cashflow) {
    return (
      <main className="flex-1 p-6 text-slate-800 text-base font-medium">
        Loading Plaid cashflow and category budgets...
      </main>
    );
  }

  const handleAddCategory = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!newCatName.trim()) return;
    await onCreateCategory({
      name: newCatName.trim(),
      group_name: newCatGroup,
      monthly_budget: parseFloat(newCatBudget) || 0,
    });
    setNewCatName("");
  };

  return (
    <main className="flex-1 flex flex-col min-w-0 bg-slate-50 overflow-y-auto p-4 sm:p-6 space-y-6">
      {/* Linked Plaid Accounts Strip */}
      <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
        {accounts.map((acct) => (
          <div
            key={acct.id}
            className="p-4 rounded-2xl border-2 border-slate-300 bg-white flex items-center justify-between shadow-sm"
          >
            <div>
              <div className="text-base font-bold text-slate-900">
                {acct.name}{" "}
                {acct.mask && (
                  <span className="text-slate-600 font-mono text-sm">
                    (&bull;&bull;{acct.mask})
                  </span>
                )}
              </div>
              <div className="text-xs font-medium text-slate-700 mt-0.5">
                {acct.institution_name} &bull; {acct.subtype}
              </div>
            </div>
            <div className="text-lg font-mono font-bold text-emerald-900 tabular-nums">
              ${acct.current_balance.toLocaleString("en-US", { minimumFractionDigits: 2 })}
            </div>
          </div>
        ))}
      </div>

      {/* Monthly Cashflow Executive Summary Cards */}
      <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-4 gap-4">
        <div className="p-5 rounded-2xl border-2 border-slate-300 bg-white shadow-sm">
          <div className="text-xs font-bold uppercase tracking-wider text-slate-700">
            Total Monthly Income ({cashflow.month})
          </div>
          <div className="text-2xl font-mono font-bold text-emerald-800 mt-1 tabular-nums">
            ${cashflow.total_income.toLocaleString("en-US", { minimumFractionDigits: 2 })}
          </div>
        </div>

        <div className="p-5 rounded-2xl border-2 border-slate-300 bg-white shadow-sm">
          <div className="text-xs font-bold uppercase tracking-wider text-slate-700">
            Core Expenses (Excl. Relocation)
          </div>
          <div className="text-2xl font-mono font-bold text-slate-900 mt-1 tabular-nums">
            ${cashflow.total_expenses_excluding_moving.toLocaleString("en-US", { minimumFractionDigits: 2 })}
          </div>
          <div className="text-xs font-bold text-emerald-800 mt-1">
            Core Savings Rate: {cashflow.savings_rate_excluding_moving_pct}%
          </div>
        </div>

        <div className="p-5 rounded-2xl border-2 border-slate-300 bg-white shadow-sm">
          <div className="text-xs font-bold uppercase tracking-wider text-slate-700">
            Total Expenses (Incl. Relocation)
          </div>
          <div className="text-2xl font-mono font-bold text-slate-900 mt-1 tabular-nums">
            ${cashflow.total_expenses_including_moving.toLocaleString("en-US", { minimumFractionDigits: 2 })}
          </div>
          <div className="text-xs font-medium text-slate-700 mt-1">
            Net Savings Rate: {cashflow.savings_rate_including_moving_pct}%
          </div>
        </div>

        <div className="p-5 rounded-2xl border-2 border-slate-300 bg-white shadow-sm">
          <div className="text-xs font-bold uppercase tracking-wider text-slate-700">
            Net Monthly Savings (Core)
          </div>
          <div className="text-2xl font-mono font-bold text-indigo-900 mt-1 tabular-nums">
            ${cashflow.net_savings_excluding_moving.toLocaleString("en-US", { minimumFractionDigits: 2 })}
          </div>
          <div className="text-xs font-medium text-slate-700 mt-1">
            ${cashflow.net_savings_including_moving.toLocaleString("en-US", { minimumFractionDigits: 2 })} after relocation
          </div>
        </div>
      </div>

      {/* Category Budgets Section */}
      <div className="rounded-2xl border-2 border-slate-300 bg-white p-4 sm:p-6 space-y-5 shadow-sm">
        <div className="flex flex-col lg:flex-row lg:items-center lg:justify-between gap-4">
          <div>
            <h3 className="text-lg font-bold text-slate-900">
              Monthly Category Budgets vs. Plaid Actual Spend ({cashflow.month})
            </h3>
            <p className="text-sm text-slate-700">
              Tap any budget target to edit it inline, or ask Gemini in chat to
              adjust category targets.
            </p>
          </div>

          <form
            onSubmit={handleAddCategory}
            className="flex flex-wrap items-center gap-2"
          >
            <input
              type="text"
              value={newCatName}
              onChange={(e) => setNewCatName(e.target.value)}
              placeholder="New category name..."
              className="min-h-[42px] text-sm bg-white border-2 border-slate-300 rounded-xl px-3 py-2 text-slate-900"
            />
            <select
              value={newCatGroup}
              onChange={(e) => setNewCatGroup(e.target.value)}
              className="min-h-[42px] text-sm bg-white border-2 border-slate-300 rounded-xl px-3 py-2 text-slate-900 font-medium"
            >
              <option value="Flexible">Flexible</option>
              <option value="Fixed">Fixed</option>
              <option value="One-Off Goal">One-Off Goal</option>
            </select>
            <input
              type="number"
              value={newCatBudget}
              onChange={(e) => setNewCatBudget(e.target.value)}
              placeholder="Budget $"
              className="min-h-[42px] text-sm bg-white border-2 border-slate-300 rounded-xl px-3 py-2 text-slate-900 w-28"
            />
            <button
              type="submit"
              className="min-h-[42px] text-sm px-4 py-2 rounded-xl bg-emerald-800 hover:bg-emerald-900 text-white font-bold"
            >
              + Add Category
            </button>
          </form>
        </div>

        {/* MOBILE CARD VIEW (< md) */}
        <div className="md:hidden space-y-3">
          {cashflow.categories.map((row) => {
            const catObj = categories.find((c) => c.name === row.category);
            const isOver = row.remaining < 0;
            const barWidth = Math.min(100, Math.max(0, row.utilization_pct));
            return (
              <div
                key={row.category}
                className="p-4 rounded-xl border-2 border-slate-300 bg-slate-50 space-y-2.5"
              >
                <div className="flex items-center justify-between">
                  <div>
                    <div className="text-base font-bold text-slate-900">
                      {row.category}
                    </div>
                    <div className="text-xs font-medium text-slate-700">
                      {row.group} &bull; {row.transaction_count} txns
                    </div>
                  </div>
                  <div
                    className={`text-sm font-mono font-bold px-2.5 py-1 rounded-lg ${
                      isOver
                        ? "bg-rose-100 text-rose-950 border border-rose-400"
                        : "bg-emerald-100 text-emerald-950 border border-emerald-400"
                    }`}
                  >
                    {isOver
                      ? `$${Math.abs(row.remaining).toFixed(2)} Over`
                      : `$${row.remaining.toFixed(2)} Left`}
                  </div>
                </div>

                <div className="w-full h-3 rounded-full bg-slate-200 overflow-hidden">
                  <div
                    className={`h-full rounded-full ${
                      isOver
                        ? "bg-rose-700"
                        : row.utilization_pct > 85
                        ? "bg-amber-600"
                        : "bg-emerald-700"
                    }`}
                    style={{ width: `${barWidth}%` }}
                  />
                </div>

                <div className="flex items-center justify-between text-sm font-mono pt-1">
                  <span>Spent: ${row.actual.toFixed(2)}</span>
                  <button
                    onClick={() => {
                      setEditingCatName(row.category);
                      setBudgetDraft(String(row.budgeted));
                    }}
                    className="font-bold text-emerald-900 underline"
                  >
                    Budget: ${row.budgeted.toFixed(2)} (Edit)
                  </button>
                </div>

                {editingCatName === row.category && catObj && (
                  <div className="flex items-center gap-2 pt-2">
                    <input
                      type="number"
                      value={budgetDraft}
                      onChange={(e) => setBudgetDraft(e.target.value)}
                      className="min-h-[40px] flex-1 text-sm bg-white border-2 border-slate-400 rounded-lg px-3 py-1 text-slate-900"
                    />
                    <button
                      onClick={async () => {
                        await onUpdateCategoryBudget(
                          catObj.id,
                          parseFloat(budgetDraft) || 0
                        );
                        setEditingCatName(null);
                      }}
                      className="min-h-[40px] text-xs font-bold px-4 py-1.5 rounded-lg bg-emerald-800 text-white"
                    >
                      Save
                    </button>
                  </div>
                )}
              </div>
            );
          })}
        </div>

        {/* DESKTOP TABLE VIEW (md+) */}
        <div className="hidden md:block overflow-x-auto">
          <table className="w-full text-left border-collapse text-sm">
            <thead>
              <tr className="border-b-2 border-slate-300 text-xs font-bold uppercase tracking-wider text-slate-800 bg-slate-100">
                <th className="py-3 px-4">Category</th>
                <th className="py-3 px-4">Group</th>
                <th className="py-3 px-4 text-right">Monthly Budget</th>
                <th className="py-3 px-4 text-right">Actual Spend</th>
                <th className="py-3 px-4 text-right">Remaining</th>
                <th className="py-3 px-4 w-56">Pace Bar</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-200">
              {cashflow.categories.map((row) => {
                const catObj = categories.find((c) => c.name === row.category);
                const isOver = row.remaining < 0;
                const barWidth = Math.min(100, Math.max(0, row.utilization_pct));
                return (
                  <tr key={row.category} className="hover:bg-slate-50">
                    <td className="py-3.5 px-4 font-bold text-slate-900 text-base">
                      {row.category}{" "}
                      <span className="text-xs font-medium text-slate-600">
                        ({row.transaction_count} txns)
                      </span>
                    </td>
                    <td className="py-3.5 px-4 text-slate-700 font-medium">
                      {row.group}
                    </td>
                    <td className="py-3.5 px-4 text-right font-mono text-base tabular-nums">
                      {editingCatName === row.category && catObj ? (
                        <div className="inline-flex items-center gap-1.5">
                          <input
                            type="number"
                            value={budgetDraft}
                            onChange={(e) => setBudgetDraft(e.target.value)}
                            className="min-h-[38px] text-sm bg-white border-2 border-slate-400 rounded-lg px-2.5 py-1 text-slate-900 w-28 text-right font-bold"
                          />
                          <button
                            onClick={async () => {
                              await onUpdateCategoryBudget(
                                catObj.id,
                                parseFloat(budgetDraft) || 0
                              );
                              setEditingCatName(null);
                            }}
                            className="min-h-[38px] text-xs font-bold px-3 py-1 rounded-lg bg-emerald-800 text-white"
                          >
                            Save
                          </button>
                        </div>
                      ) : (
                        <button
                          onClick={() => {
                            setEditingCatName(row.category);
                            setBudgetDraft(String(row.budgeted));
                          }}
                          className="text-slate-900 hover:text-emerald-900 font-bold underline decoration-2 decoration-emerald-700/60"
                          title="Tap to edit monthly budget target"
                        >
                          ${row.budgeted.toFixed(2)}
                        </button>
                      )}
                    </td>
                    <td className="py-3.5 px-4 text-right font-mono text-base font-medium text-slate-900 tabular-nums">
                      ${row.actual.toFixed(2)}
                    </td>
                    <td
                      className={`py-3.5 px-4 text-right font-mono text-base font-bold tabular-nums ${
                        isOver ? "text-rose-800" : "text-emerald-800"
                      }`}
                    >
                      {isOver
                        ? `-$${Math.abs(row.remaining).toFixed(2)}`
                        : `$${row.remaining.toFixed(2)}`}
                    </td>
                    <td className="py-3.5 px-4">
                      <div className="w-full h-3 rounded-full bg-slate-200 overflow-hidden">
                        <div
                          className={`h-full rounded-full ${
                            isOver
                              ? "bg-rose-700"
                              : row.utilization_pct > 85
                              ? "bg-amber-600"
                              : "bg-emerald-700"
                          }`}
                          style={{ width: `${barWidth}%` }}
                        />
                      </div>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </div>
    </main>
  );
}
