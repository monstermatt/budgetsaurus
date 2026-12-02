"use client";

import React from "react";
import { HouseholdUser } from "@/lib/api";

export type WorkspaceTab = "chat" | "transactions" | "cashflow";
export type FontScale = "normal" | "large" | "xlarge";

interface HeaderProps {
  activeUser: HouseholdUser;
  activeTab: WorkspaceTab;
  onSelectTab: (tab: WorkspaceTab) => void;
  needsReviewCount: number;
  openPinsCount: number;
  linkedBanksCount: number;
  showMobilePins: boolean;
  onToggleMobilePins: () => void;
  fontScale: FontScale;
  onChangeFontScale: (scale: FontScale) => void;
  onSwitchDemoPartner?: () => void;
  isDemoMode: boolean;
  onSyncPlaid: () => void;
  syncingPlaid: boolean;
  onConnectBank: () => void;
  connectingBank: boolean;
  onOpenBanksModal: () => void;
  onOpenContextModal: () => void;
  onSignOut?: () => void;
}

export function Header({
  activeUser,
  activeTab,
  onSelectTab,
  needsReviewCount,
  openPinsCount,
  linkedBanksCount,
  showMobilePins,
  onToggleMobilePins,
  fontScale,
  onChangeFontScale,
  onSwitchDemoPartner,
  isDemoMode,
  onSyncPlaid,
  syncingPlaid,
  onConnectBank,
  connectingBank,
  onOpenBanksModal,
  onOpenContextModal,
  onSignOut,
}: HeaderProps) {
  return (
    <header className="border-b-2 border-slate-300 bg-white px-4 py-3.5 sm:px-6 flex flex-col gap-3.5 shadow-sm">
      {/* Top Row: Brand + Action Controls */}
      <div className="flex flex-col lg:flex-row lg:items-center lg:justify-between gap-3.5">
        <div className="flex items-start sm:items-center gap-3.5">
          <div className="h-11 w-11 shrink-0 rounded-xl bg-emerald-800 text-white flex items-center justify-center font-bold text-lg shadow-sm">
            BSR
          </div>
          <div>
            <div className="flex flex-wrap items-center gap-2.5">
              <h1 className="text-xl sm:text-2xl font-bold text-slate-900 tracking-tight">
                BudgetSaurusRex Analyst
              </h1>
              <span className="text-xs font-semibold px-2.5 py-1 rounded-full bg-emerald-100 text-emerald-900 border border-emerald-400">
                Rawr
              </span>
            </div>
            <p className="text-sm text-slate-700 mt-0.5">
              Shared Gemini Categorization, Monthly Cashflow &amp; Budgeting
            </p>
          </div>
        </div>

        {/* Action Buttons & Accessibility Font Size Controls */}
        <div className="flex flex-wrap items-center gap-2.5">
          {/* Font Scale Switcher for Near/Far-Sighted Comfort */}
          <div
            className="inline-flex items-center rounded-lg border-2 border-slate-300 bg-slate-100 p-0.5"
            role="group"
            aria-label="Text size adjustment"
          >
            <span className="text-xs font-semibold text-slate-700 px-2">
              Text Size:
            </span>
            {(
              [
                { id: "normal", label: "A" },
                { id: "large", label: "A+" },
                { id: "xlarge", label: "A++" },
              ] as { id: FontScale; label: string }[]
            ).map((opt) => (
              <button
                key={opt.id}
                type="button"
                onClick={() => onChangeFontScale(opt.id)}
                className={`min-h-[36px] px-2.5 py-1 rounded-md text-xs font-bold transition ${fontScale === opt.id
                  ? "bg-slate-900 text-white shadow-sm"
                  : "text-slate-800 hover:bg-slate-200"
                  }`}
                title={`Set text size to ${opt.id}`}
              >
                {opt.label}
              </button>
            ))}
          </div>

          <button
            onClick={onConnectBank}
            disabled={connectingBank}
            className="min-h-[42px] text-sm px-4 py-2 rounded-lg bg-emerald-800 hover:bg-emerald-900 text-white font-semibold transition shadow-sm disabled:opacity-50"
          >
            {connectingBank ? "Connecting..." : "+ Connect Bank"}
          </button>

          <button
            onClick={onSyncPlaid}
            disabled={syncingPlaid}
            className="min-h-[42px] text-sm px-3.5 py-2 rounded-lg bg-white hover:bg-emerald-50 text-emerald-900 border-2 border-emerald-700 font-semibold transition disabled:opacity-50"
          >
            {syncingPlaid ? "Syncing..." : "Sync Plaid"}
          </button>

          <button
            onClick={onOpenBanksModal}
            className="min-h-[42px] text-sm px-3.5 py-2 rounded-lg bg-white hover:bg-slate-100 text-slate-900 border-2 border-slate-300 font-semibold transition"
          >
            Banks &amp; Backups ({linkedBanksCount})
          </button>

          <button
            onClick={onOpenContextModal}
            className="min-h-[42px] text-sm px-3.5 py-2 rounded-lg bg-white hover:bg-slate-100 text-slate-900 border-2 border-slate-300 font-semibold transition"
          >
            Context &amp; Presets
          </button>

          {/* Active Partner Badge & Switcher */}
          <div className="flex flex-wrap items-center gap-2 sm:pl-2 sm:border-l-2 sm:border-slate-300">
            <span className="text-sm px-3 py-1.5 rounded-full bg-indigo-100 text-indigo-950 border border-indigo-400 font-semibold">
              {activeUser.name}
            </span>

            {isDemoMode && onSwitchDemoPartner && (
              <button
                onClick={onSwitchDemoPartner}
                title="Toggle between You and Spouse to test shared threads and attribution"
                className="min-h-[40px] text-sm px-3 py-1.5 rounded-lg bg-amber-100 hover:bg-amber-200 text-amber-950 border-2 border-amber-500 font-semibold transition"
              >
                Switch Partner
              </button>
            )}

            {!isDemoMode && onSignOut && (
              <button
                onClick={onSignOut}
                className="min-h-[40px] text-sm px-3 py-1.5 rounded-lg bg-slate-200 hover:bg-slate-300 text-slate-900 font-semibold"
              >
                Sign Out
              </button>
            )}
          </div>
        </div>
      </div>

      {/* Primary Navigation Bar (Mobile-responsive full-width touch tabs) */}
      <div className="flex flex-wrap items-center justify-between gap-2 pt-2.5 border-t border-slate-200">
        <nav
          className="grid grid-cols-1 sm:grid-cols-3 gap-2 w-full sm:w-auto"
          aria-label="Main workspace tabs"
        >
          <button
            onClick={() => onSelectTab("chat")}
            className={`min-h-[44px] text-sm sm:text-base px-4 py-2 rounded-lg font-bold transition text-left sm:text-center ${activeTab === "chat"
              ? "bg-emerald-800 text-white shadow-sm"
              : "bg-slate-100 text-slate-800 hover:bg-slate-200 border border-slate-300"
              }`}
          >
            1. AI Check-In Chat
          </button>

          <button
            onClick={() => onSelectTab("transactions")}
            className={`min-h-[44px] text-sm sm:text-base px-4 py-2 rounded-lg font-bold transition flex items-center justify-between sm:justify-center gap-2 ${activeTab === "transactions"
              ? "bg-emerald-800 text-white shadow-sm"
              : "bg-slate-100 text-slate-800 hover:bg-slate-200 border border-slate-300"
              }`}
          >
            <span>2. Transactions &amp; Categories</span>
            {needsReviewCount > 0 && (
              <span
                className={`text-xs px-2 py-0.5 rounded-full font-bold ${activeTab === "transactions"
                  ? "bg-amber-300 text-slate-950"
                  : "bg-amber-200 text-amber-950 border border-amber-500"
                  }`}
              >
                {needsReviewCount} Review
              </span>
            )}
          </button>

          <button
            onClick={() => onSelectTab("cashflow")}
            className={`min-h-[44px] text-sm sm:text-base px-4 py-2 rounded-lg font-bold transition text-left sm:text-center ${activeTab === "cashflow"
              ? "bg-emerald-800 text-white shadow-sm"
              : "bg-slate-100 text-slate-800 hover:bg-slate-200 border border-slate-300"
              }`}
          >
            3. Cashflow &amp; Budgets
          </button>
        </nav>

        {/* Mobile/Tablet toggle for Pinned Action Board */}
        <button
          type="button"
          onClick={onToggleMobilePins}
          className="xl:hidden min-h-[44px] w-full sm:w-auto text-sm px-4 py-2 rounded-lg bg-indigo-50 hover:bg-indigo-100 text-indigo-950 border-2 border-indigo-400 font-bold transition"
        >
          {showMobilePins
            ? "Hide Pinned Action Board"
            : `Pinned Action Board (${openPinsCount} Open)`}
        </button>
      </div>
    </header>
  );
}
