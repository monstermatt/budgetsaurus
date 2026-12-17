"use client";

import React, { useEffect, useState } from "react";

const CATEGORY_GROUPS = ["Flexible", "Fixed", "One-Off Goal"] as const;

interface AddCategoryModalProps {
  existingNames: string[];
  onClose: () => void;
  onCreate: (payload: {
    name: string;
    group_name: string;
    monthly_budget: number;
  }) => Promise<void>;
}

export function AddCategoryModal({
  existingNames,
  onClose,
  onCreate,
}: AddCategoryModalProps) {
  const [name, setName] = useState("");
  const [groupName, setGroupName] = useState<string>("Flexible");
  const [monthlyBudget, setMonthlyBudget] = useState("200");
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    const handleKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape" && !saving) {
        onClose();
      }
    };
    window.addEventListener("keydown", handleKeyDown);
    return () => window.removeEventListener("keydown", handleKeyDown);
  }, [onClose, saving]);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);

    const trimmedName = name.trim();
    if (!trimmedName) {
      setError("Please enter a category name.");
      return;
    }

    const isDuplicate = existingNames.some(
      (existing) => existing.trim().toLowerCase() === trimmedName.toLowerCase()
    );
    if (isDuplicate) {
      setError(`Category "${trimmedName}" already exists.`);
      return;
    }

    const parsedBudget = Number(monthlyBudget);
    if (
      monthlyBudget.trim() === "" ||
      !Number.isFinite(parsedBudget) ||
      parsedBudget < 0
    ) {
      setError("Please enter a valid monthly budget ($0 or more).");
      return;
    }

    setSaving(true);
    try {
      await onCreate({
        name: trimmedName,
        group_name: groupName,
        monthly_budget: Math.round(parsedBudget * 100) / 100,
      });
      onClose();
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Failed to create category."
      );
    } finally {
      setSaving(false);
    }
  };

  return (
    <div
      className="fixed inset-0 z-50 bg-slate-900/60 backdrop-blur-sm flex items-center justify-center p-4"
      onClick={(e) => {
        if (e.target === e.currentTarget && !saving) {
          onClose();
        }
      }}
    >
      <div
        role="dialog"
        aria-modal="true"
        aria-labelledby="add-category-modal-title"
        className="bg-white border-2 border-slate-300 rounded-2xl max-w-md w-full p-5 sm:p-6 space-y-5 shadow-xl"
      >
        <div className="flex items-start justify-between gap-3 border-b-2 border-slate-200 pb-3.5">
          <div>
            <h2
              id="add-category-modal-title"
              className="text-lg font-bold text-slate-900"
            >
              Add Budget Category
            </h2>
            <p className="text-xs font-medium text-slate-600 mt-0.5">
              Create a new household spending category and monthly target.
            </p>
          </div>
          <button
            type="button"
            disabled={saving}
            onClick={onClose}
            className="min-h-[40px] text-sm font-semibold px-3.5 py-1.5 rounded-lg bg-slate-100 text-slate-900 hover:bg-slate-200 border border-slate-300 disabled:opacity-50"
          >
            Close
          </button>
        </div>

        {error && (
          <div
            role="alert"
            className="p-3 rounded-xl border-2 border-rose-400 bg-rose-50 text-rose-950 text-sm font-semibold"
          >
            {error}
          </div>
        )}

        <form onSubmit={handleSubmit} className="space-y-4">
          <div>
            <label
              htmlFor="new-category-name"
              className="block text-xs font-bold uppercase tracking-wider text-slate-800 mb-1.5"
            >
              Category Name
            </label>
            <input
              id="new-category-name"
              type="text"
              autoFocus
              maxLength={120}
              disabled={saving}
              value={name}
              onChange={(e) => {
                setName(e.target.value);
                if (error) setError(null);
              }}
              placeholder="e.g. Travel, Pets, Childcare"
              className="w-full min-h-[44px] text-sm bg-white border-2 border-slate-300 rounded-xl px-3 py-2 text-slate-900 focus:border-emerald-700 focus:outline-none disabled:opacity-50"
            />
          </div>

          <div>
            <label
              htmlFor="new-category-group"
              className="block text-xs font-bold uppercase tracking-wider text-slate-800 mb-1.5"
            >
              Group
            </label>
            <select
              id="new-category-group"
              disabled={saving}
              value={groupName}
              onChange={(e) => setGroupName(e.target.value)}
              className="w-full min-h-[44px] text-sm bg-white border-2 border-slate-300 rounded-xl px-3 py-2 text-slate-900 font-medium focus:border-emerald-700 focus:outline-none disabled:opacity-50"
            >
              {CATEGORY_GROUPS.map((group) => (
                <option key={group} value={group}>
                  {group}
                </option>
              ))}
            </select>
          </div>

          <div>
            <label
              htmlFor="new-category-budget"
              className="block text-xs font-bold uppercase tracking-wider text-slate-800 mb-1.5"
            >
              Monthly Budget
            </label>
            <div className="relative">
              <span className="pointer-events-none absolute inset-y-0 left-3 flex items-center text-sm font-bold text-slate-600">
                $
              </span>
              <input
                id="new-category-budget"
                type="number"
                min="0"
                step="0.01"
                inputMode="decimal"
                disabled={saving}
                value={monthlyBudget}
                onChange={(e) => {
                  setMonthlyBudget(e.target.value);
                  if (error) setError(null);
                }}
                placeholder="0.00"
                className="w-full min-h-[44px] text-sm font-mono bg-white border-2 border-slate-300 rounded-xl pl-7 pr-3 py-2 text-slate-900 focus:border-emerald-700 focus:outline-none disabled:opacity-50"
              />
            </div>
          </div>

          <div className="flex justify-end gap-2.5 pt-2">
            <button
              type="button"
              disabled={saving}
              onClick={onClose}
              className="min-h-[44px] text-sm font-semibold px-4 py-2 rounded-xl bg-slate-100 hover:bg-slate-200 text-slate-900 border border-slate-300 disabled:opacity-50"
            >
              Cancel
            </button>
            <button
              type="submit"
              disabled={saving}
              className="min-h-[44px] text-sm font-bold px-5 py-2 rounded-xl bg-emerald-800 hover:bg-emerald-900 text-white disabled:opacity-50"
            >
              {saving ? "Adding..." : "Add Category"}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}
