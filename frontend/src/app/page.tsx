"use client";

import React, { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { signOut, useSession } from "next-auth/react";
import { useRouter } from "next/navigation";
import {
  BudgetCategory,
  CashflowAndBudgetSummary,
  ChatMessage,
  createCategory,
  createMerchantRule,
  createPinnedItem,
  createPlaidLinkToken,
  createThread,
  deleteMerchantRule,
  deletePinnedItem,
  deletePlaidItem,
  exchangePlaidPublicToken,
  fetchCashflowSummary,
  fetchCategories,
  fetchHouseholdSettings,
  fetchMerchantRules,
  fetchPinnedItems,
  fetchPlaidAccounts,
  fetchPlaidItems,
  fetchPlaidStatus,
  fetchThreadDetail,
  fetchThreads,
  fetchTransactions,
  HouseholdSettings,
  HouseholdUser,
  MerchantRule,
  PinnedItem,
  PlaidAccount,
  PlaidConfigStatus,
  PlaidItemSummary,
  PlaidTransaction,
  PresetButton,
  purgeDemoPlaidData,
  saveHouseholdSettings,
  seedPlaidSandbox,
  sendThreadMessage,
  syncPlaidTransactions,
  syncSinglePlaidItem,
  ThreadDetail,
  ThreadSummary,
  togglePinnedItemStatus,
  updateCategoryBudget,
  updateTransaction,
} from "@/lib/api";
import { FontScale, Header, WorkspaceTab } from "@/components/Header";
import { ThreadSidebar } from "@/components/ThreadSidebar";
import { ChatWorkspace } from "@/components/ChatWorkspace";
import { TransactionsTab } from "@/components/TransactionsTab";
import { CashflowBudgetsTab } from "@/components/CashflowBudgetsTab";
import { PinnedBoard } from "@/components/PinnedBoard";
import { HouseholdContextModal } from "@/components/HouseholdContextModal";
import {
  ConnectedBanksModal,
  ModalFeedback,
} from "@/components/ConnectedBanksModal";

declare global {
  interface Window {
    Plaid?: {
      create: (config: {
        token: string;
        receivedRedirectUri?: string;
        onSuccess: (
          public_token: string,
          metadata: { institution?: { name?: string; institution_id?: string } }
        ) => void;
        onExit?: (
          err: {
            display_message?: string | null;
            error_message?: string | null;
            error_code?: string | null;
          } | null,
          metadata?: unknown
        ) => void;
      }) => { open: () => void; destroy?: () => void };
    };
  }
}

const DEMO_PARTNERS: HouseholdUser[] = [
  { name: "Matt", email: "m.thompson06@gmail.com" },
  { name: "Spouse", email: "spouse@example.com" },
];

const FONT_SCALE_PX: Record<FontScale, string> = {
  normal: "17px",
  large: "19.5px",
  xlarge: "22px",
};

export default function HomePage() {
  const { data: session, status } = useSession();
  const router = useRouter();
  const isDevBypass = process.env.NEXT_PUBLIC_DEV_BYPASS_AUTH === "true";

  const [demoPartnerIndex, setDemoPartnerIndex] = useState(0);
  const sessionEmail = session?.user?.email || "";
  const sessionName = session?.user?.name || "";

  const activeUser: HouseholdUser = useMemo(() => {
    if (sessionEmail) {
      return {
        name: sessionName || sessionEmail.split("@")[0],
        email: sessionEmail,
      };
    }
    return DEMO_PARTNERS[demoPartnerIndex];
  }, [sessionEmail, sessionName, demoPartnerIndex]);

  const [activeTab, setActiveTab] = useState<WorkspaceTab>("chat");
  const [fontScale, setFontScale] = useState<FontScale>("normal");
  const [showMobilePins, setShowMobilePins] = useState(false);

  const [settings, setSettings] = useState<HouseholdSettings | null>(null);
  const [threads, setThreads] = useState<ThreadSummary[]>([]);
  const [activeThread, setActiveThread] = useState<ThreadDetail | null>(null);
  const [pins, setPins] = useState<PinnedItem[]>([]);

  // Plaid & Local DB state
  const [plaidItems, setPlaidItems] = useState<PlaidItemSummary[]>([]);
  const [plaidStatus, setPlaidStatus] = useState<PlaidConfigStatus | null>(
    null
  );
  const [transactions, setTransactions] = useState<PlaidTransaction[]>([]);
  const [categories, setCategories] = useState<BudgetCategory[]>([]);
  const [rules, setRules] = useState<MerchantRule[]>([]);
  const [accounts, setAccounts] = useState<PlaidAccount[]>([]);
  const [cashflow, setCashflow] = useState<CashflowAndBudgetSummary | null>(
    null
  );

  const [sending, setSending] = useState(false);
  const [syncingPlaid, setSyncingPlaid] = useState(false);
  const [connectingBank, setConnectingBank] = useState(false);
  const [showContextModal, setShowContextModal] = useState(false);
  const [showBanksModal, setShowBanksModal] = useState(false);
  const [bannerNotice, setBannerNotice] = useState<string | null>(null);
  const [bannerNoticeType, setBannerNoticeType] = useState<
    "success" | "error" | "info"
  >("success");
  const bannerTimeoutRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const plaidHandlerRef = useRef<{
    open: () => void;
    destroy?: () => void;
  } | null>(null);
  const [modalFeedback, setModalFeedback] = useState<ModalFeedback | null>(
    null
  );

  const destroyPlaidHandler = useCallback(() => {
    const existing = plaidHandlerRef.current;
    plaidHandlerRef.current = null;
    if (existing?.destroy) {
      try {
        existing.destroy();
      } catch (err) {
        console.warn("Failed to destroy Plaid Link handler:", err);
      }
    }
  }, []);

  useEffect(() => {
    return () => {
      destroyPlaidHandler();
      if (bannerTimeoutRef.current) {
        clearTimeout(bannerTimeoutRef.current);
      }
    };
  }, [destroyPlaidHandler]);

  useEffect(() => {
    if (status === "unauthenticated" && !isDevBypass) {
      router.replace("/login");
    }
  }, [status, isDevBypass, router]);

  useEffect(() => {
    const saved = window.localStorage.getItem(
      "hb_font_scale"
    ) as FontScale | null;
    if (saved && FONT_SCALE_PX[saved]) {
      setFontScale(saved);
      document.documentElement.style.setProperty(
        "--root-font-size",
        FONT_SCALE_PX[saved]
      );
    }
  }, []);

  const handleChangeFontScale = (scale: FontScale) => {
    setFontScale(scale);
    window.localStorage.setItem("hb_font_scale", scale);
    document.documentElement.style.setProperty(
      "--root-font-size",
      FONT_SCALE_PX[scale]
    );
  };

  const showNotice = useCallback(
    (msg: string, type: "success" | "error" | "info" = "success") => {
      if (bannerTimeoutRef.current) {
        clearTimeout(bannerTimeoutRef.current);
      }
      setBannerNoticeType(type);
      setBannerNotice(msg);
      setModalFeedback({ type, text: msg });
      bannerTimeoutRef.current = setTimeout(() => {
        setBannerNotice(null);
        bannerTimeoutRef.current = null;
      }, type === "error" ? 10000 : 7000);
    },
    []
  );

  const refreshInFlightRef = useRef(false);

  const refreshFinancialData = useCallback(async () => {
    if (refreshInFlightRef.current) return;
    refreshInFlightRef.current = true;
    try {
      const [
        loadedItems,
        loadedStatus,
        loadedTxns,
        loadedCats,
        loadedRules,
        loadedAccts,
        loadedCashflow,
      ] = await Promise.all([
        fetchPlaidItems(activeUser),
        fetchPlaidStatus(activeUser),
        fetchTransactions(activeUser),
        fetchCategories(activeUser),
        fetchMerchantRules(activeUser),
        fetchPlaidAccounts(activeUser),
        fetchCashflowSummary(activeUser),
      ]);
      setPlaidItems(loadedItems);
      setPlaidStatus(loadedStatus);
      setTransactions(loadedTxns);
      setCategories(loadedCats);
      setRules(loadedRules);
      setAccounts(loadedAccts);
      setCashflow(loadedCashflow);
    } finally {
      refreshInFlightRef.current = false;
    }
  }, [activeUser]);

  const initialThreadLoadedRef = useRef(false);
  const loadedForUserEmailRef = useRef<string | null>(null);

  const loadWorkspace = useCallback(async () => {
    try {
      const [loadedSettings, loadedThreads, loadedPins] = await Promise.all([
        fetchHouseholdSettings(activeUser),
        fetchThreads(activeUser),
        fetchPinnedItems(activeUser),
        refreshFinancialData(),
      ]);
      setSettings(loadedSettings);
      setThreads(loadedThreads);
      setPins(loadedPins);

      if (loadedThreads.length > 0 && !initialThreadLoadedRef.current) {
        initialThreadLoadedRef.current = true;
        const detail = await fetchThreadDetail(
          activeUser,
          loadedThreads[0].id
        );
        setActiveThread((prev) => prev || detail);
      }
    } catch (err) {
      console.error("Failed to load household workspace:", err);
      const message =
        err instanceof Error ? err.message : "Failed to load household workspace.";
      showNotice(`Failed to load workspace: ${message}`, "error");
    }
  }, [activeUser, refreshFinancialData, showNotice]);

  useEffect(() => {
    if (status === "loading") return;
    if (status === "unauthenticated" && !isDevBypass) return;
    if (!activeUser.email) return;
    if (loadedForUserEmailRef.current === activeUser.email) return;
    loadedForUserEmailRef.current = activeUser.email;
    void loadWorkspace();
  }, [status, isDevBypass, activeUser.email, loadWorkspace]);

  const handleSelectThread = async (threadId: number) => {
    try {
      const detail = await fetchThreadDetail(activeUser, threadId);
      setActiveThread(detail);
    } catch (err) {
      console.error("Failed to load thread:", err);
      showNotice(
        `Failed to load conversation: ${(err as Error).message}`,
        "error"
      );
    }
  };

  const handleCreateThread = async (title: string) => {
    try {
      const created = await createThread(activeUser, title);
      const updatedList = await fetchThreads(activeUser);
      setThreads(updatedList);
      setActiveThread(created);
    } catch (err) {
      console.error("Failed to create thread:", err);
      showNotice(
        `Failed to create conversation: ${(err as Error).message}`,
        "error"
      );
    }
  };

  const handleSendMessage = async (prompt: string, presetId?: string) => {
    setSending(true);
    try {
      let targetThreadId = activeThread?.id;
      if (!targetThreadId) {
        const created = await createThread(
          activeUser,
          `Budget Check-In (${new Date().toLocaleDateString("en-US", {
            month: "short",
            day: "numeric",
          })})`
        );
        targetThreadId = created.id;
      }

      await sendThreadMessage(activeUser, targetThreadId, prompt, presetId);
      const [updatedDetail, updatedThreads] = await Promise.all([
        fetchThreadDetail(activeUser, targetThreadId),
        fetchThreads(activeUser),
        refreshFinancialData(),
      ]);
      setActiveThread(updatedDetail);
      setThreads(updatedThreads);
    } catch (err) {
      console.error("Failed to send Gemini message:", err);
      const message =
        err instanceof Error ? err.message : "Failed to run Gemini query.";
      showNotice(`Gemini error: ${message}`, "error");
    } finally {
      setSending(false);
    }
  };

  const handlePinInsight = async (message: ChatMessage) => {
    try {
      const firstLine =
        message.content_markdown
          .split("\n")
          .map((l) => l.replace(/^[#*>\-\d.]+\s*/, "").trim())
          .find((l) => l.length > 10) || "Pinned Gemini Budget Insight";

      await createPinnedItem(activeUser, {
        title: firstLine.slice(0, 140),
        notes: `From ${message.author_name} in "${
          activeThread?.title || "Check-In"
        }"`,
        source_message_id: message.id,
      });
      setPins(await fetchPinnedItems(activeUser));
      showNotice("Pinned insight to the shared Household Action Board.");
    } catch (err) {
      console.error("Failed to pin insight:", err);
      showNotice(
        `Failed to pin insight: ${(err as Error).message}`,
        "error"
      );
    }
  };

  const handleCreatePin = async (title: string, notes: string) => {
    try {
      await createPinnedItem(activeUser, { title, notes });
      setPins(await fetchPinnedItems(activeUser));
    } catch (err) {
      console.error("Failed to create pinned item:", err);
      showNotice(
        `Failed to add action item: ${(err as Error).message}`,
        "error"
      );
    }
  };

  const handleTogglePin = async (
    pinId: number,
    nextStatus: "open" | "done"
  ) => {
    try {
      await togglePinnedItemStatus(activeUser, pinId, nextStatus);
      setPins(await fetchPinnedItems(activeUser));
    } catch (err) {
      console.error("Failed to update pinned item:", err);
      showNotice(
        `Failed to update action item: ${(err as Error).message}`,
        "error"
      );
    }
  };

  const handleDeletePin = async (pinId: number) => {
    try {
      await deletePinnedItem(activeUser, pinId);
      setPins(await fetchPinnedItems(activeUser));
    } catch (err) {
      console.error("Failed to delete pinned item:", err);
      showNotice(
        `Failed to delete action item: ${(err as Error).message}`,
        "error"
      );
    }
  };

  const handleSyncPlaid = async () => {
    setSyncingPlaid(true);
    try {
      const res = await syncPlaidTransactions(activeUser);
      await refreshFinancialData();
      if (res.status === "no_linked_banks") {
        setShowBanksModal(true);
        showNotice(
          "No bank accounts are linked yet. Connect a bank via Plaid Link or load sample data.",
          "info"
        );
      } else if (res.errors && res.errors.length > 0) {
        const errSummary = res.errors
          .map(
            (e) =>
              `${e.institution_name}: ${
                e.needs_reauth ? "Re-authentication required" : e.message
              }`
          )
          .join("; ");
        setShowBanksModal(true);
        showNotice(
          `Synced ${res.items_synced} bank(s) (+${res.added} added, ${res.modified} updated), but ${res.errors.length} bank(s) need attention — ${errSummary}`,
          "error"
        );
      } else {
        showNotice(
          `Plaid sync complete (${res.mode}): +${res.added} added, ${res.modified} updated across ${res.items_synced} institution(s).`,
          "success"
        );
      }
    } catch (err) {
      showNotice(`Plaid sync error: ${(err as Error).message}`, "error");
    } finally {
      setSyncingPlaid(false);
    }
  };

  const openPlaidLinkModal = async (itemDbId?: number) => {
    setConnectingBank(true);
    setModalFeedback(null);
    try {
      const tokenRes = await createPlaidLinkToken(activeUser, itemDbId);
      if (!tokenRes.plaid_configured || !tokenRes.link_token) {
        setShowBanksModal(true);
        showNotice(
          "PLAID_CLIENT_ID and PLAID_SECRET are not configured in .env yet. Add them to .env and restart the backend, or click 'Load Sandbox / Sample Data'.",
          "info"
        );
        return;
      }

      const linkMode = tokenRes.mode || (itemDbId ? "update" : "create");

      // Persist session in sessionStorage so /plaid-oauth can resume if the bank uses an OAuth redirect
      window.sessionStorage.setItem("plaid_link_token", tokenRes.link_token);
      window.sessionStorage.setItem(
        "plaid_link_session",
        JSON.stringify({
          link_token: tokenRes.link_token,
          mode: linkMode,
          item_db_id: itemDbId ?? null,
        })
      );

      if (!window.Plaid) {
        await new Promise<void>((resolve, reject) => {
          const script = document.createElement("script");
          script.src =
            "https://cdn.plaid.com/link/v2/stable/link-initialize.js";
          script.async = true;
          script.onload = () => resolve();
          script.onerror = () =>
            reject(new Error("Failed to load Plaid Link script from cdn.plaid.com"));
          document.body.appendChild(script);
        });
      }

      if (window.Plaid) {
        destroyPlaidHandler();
        const handler = window.Plaid.create({
          token: tokenRes.link_token,
          onSuccess: async (public_token, metadata) => {
            window.sessionStorage.removeItem("plaid_link_token");
            window.sessionStorage.removeItem("plaid_link_session");
            try {
              if (linkMode === "update" && itemDbId) {
                const synced = await syncSinglePlaidItem(activeUser, itemDbId);
                await refreshFinancialData();
                showNotice(
                  `Updated login for ${synced.institution_name} and synced (+${synced.added} added, ${synced.modified} updated).`,
                  "success"
                );
              } else {
                const exch = await exchangePlaidPublicToken(activeUser, {
                  public_token,
                  institution_id: metadata?.institution?.institution_id,
                  institution_name: metadata?.institution?.name || "Linked Bank",
                });
                await refreshFinancialData();
                if (
                  exch.sync_summary.pending_initial_history ||
                  exch.sync_summary.added === 0
                ) {
                  showNotice(
                    `Connected ${exch.institution_name} via Plaid! Plaid is fetching up to 2 years of transaction history in the background — click Sync Plaid in ~30 seconds if transactions don't appear yet.`,
                    "success"
                  );
                } else {
                  showNotice(
                    `Connected ${exch.institution_name} via Plaid! Synced ${exch.sync_summary.added} transactions.`,
                    "success"
                  );
                }
              }
            } catch (err) {
              console.error("Plaid post-Link error:", err);
              showNotice(
                `Bank authorized, but token exchange/sync failed: ${(err as Error).message}`,
                "error"
              );
            } finally {
              destroyPlaidHandler();
            }
          },
          onExit: (err) => {
            window.sessionStorage.removeItem("plaid_link_token");
            window.sessionStorage.removeItem("plaid_link_session");
            destroyPlaidHandler();
            if (err) {
              const reason =
                err.display_message ||
                err.error_message ||
                err.error_code ||
                "Plaid Link exited with an error.";
              showNotice(`Plaid Link error: ${reason}`, "error");
            }
          },
        });
        plaidHandlerRef.current = handler;
        handler.open();
      }
    } catch (err) {
      console.error("Plaid connect error:", err);
      setShowBanksModal(true);
      showNotice(`Plaid connection error: ${(err as Error).message}`, "error");
    } finally {
      setConnectingBank(false);
    }
  };

  const handleUnlinkBank = async (itemDbId: number) => {
    try {
      const res = await deletePlaidItem(activeUser, itemDbId);
      await refreshFinancialData();
      showNotice(
        `Unlinked ${res.institution_name} and removed ${res.transactions_removed} transactions.`
      );
    } catch (err) {
      console.error("Failed to unlink bank:", err);
      showNotice(`Failed to unlink bank: ${(err as Error).message}`, "error");
    }
  };

  const handlePurgeDemoData = async () => {
    try {
      const res = await purgeDemoPlaidData(activeUser);
      await refreshFinancialData();
      showNotice(
        `Purged sample data (${res.items_removed} demo institution, ${res.transactions_removed} sample transactions removed).`
      );
    } catch (err) {
      console.error("Failed to purge demo data:", err);
      showNotice(
        `Failed to purge sample data: ${(err as Error).message}`,
        "error"
      );
    }
  };

  const handleSeedDemoData = async () => {
    try {
      const seeded = await seedPlaidSandbox(activeUser);
      await refreshFinancialData();
      showNotice(
        `Loaded ${seeded.institution_name} (${seeded.transactions_seeded} transactions).`
      );
    } catch (err) {
      console.error("Failed to load sample data:", err);
      showNotice(
        `Failed to load sample data: ${(err as Error).message}`,
        "error"
      );
    }
  };

  const handleUpdateTransaction = async (
    txnId: number,
    payload: {
      category?: string;
      notes?: string;
      needs_review?: boolean;
      create_rule_for_merchant?: boolean;
    }
  ) => {
    try {
      const updated = await updateTransaction(activeUser, txnId, payload);
      await refreshFinancialData();
      if (payload.create_rule_for_merchant) {
        showNotice(
          `Saved rule: Always categorize "${updated.merchant_name}" as "${updated.category}".`
        );
      }
    } catch (err) {
      console.error("Failed to update transaction:", err);
      showNotice(
        `Failed to update transaction: ${(err as Error).message}`,
        "error"
      );
    }
  };

  const handleCreateRule = async (
    merchantPattern: string,
    categoryName: string
  ) => {
    try {
      await createMerchantRule(activeUser, {
        merchant_pattern: merchantPattern,
        category_name: categoryName,
        apply_to_existing: true,
      });
      await refreshFinancialData();
      showNotice(
        `Created rule "${merchantPattern}" -> ${categoryName} and applied to matching transactions.`
      );
    } catch (err) {
      console.error("Failed to create rule:", err);
      showNotice(`Failed to create rule: ${(err as Error).message}`, "error");
    }
  };

  const handleDeleteRule = async (ruleId: number) => {
    try {
      await deleteMerchantRule(activeUser, ruleId);
      setRules(await fetchMerchantRules(activeUser));
    } catch (err) {
      console.error("Failed to delete rule:", err);
      showNotice(`Failed to delete rule: ${(err as Error).message}`, "error");
    }
  };

  const handleUpdateCategoryBudget = async (
    categoryId: number,
    monthlyBudget: number
  ) => {
    try {
      await updateCategoryBudget(activeUser, categoryId, {
        monthly_budget: monthlyBudget,
      });
      await refreshFinancialData();
      showNotice("Updated monthly category budget target.");
    } catch (err) {
      console.error("Failed to update category budget:", err);
      showNotice(
        `Failed to update category budget: ${(err as Error).message}`,
        "error"
      );
    }
  };

  const handleCreateCategory = async (payload: {
    name: string;
    group_name: string;
    monthly_budget: number;
  }) => {
    try {
      await createCategory(activeUser, payload);
      await refreshFinancialData();
      showNotice(`Created household budget category "${payload.name}".`);
    } catch (err) {
      console.error("Failed to create category:", err);
      showNotice(
        `Failed to create category: ${(err as Error).message}`,
        "error"
      );
      throw err;
    }
  };

  const handleSaveSettings = async (payload: {
    context_prompt: string;
    presets: PresetButton[];
  }) => {
    try {
      const updated = await saveHouseholdSettings(activeUser, payload);
      setSettings(updated);
      showNotice("Updated shared Household Financial Context & Presets.");
    } catch (err) {
      console.error("Failed to save settings:", err);
      showNotice(
        `Failed to save household settings: ${(err as Error).message}`,
        "error"
      );
    }
  };

  if (status === "loading" || (status === "unauthenticated" && !isDevBypass)) {
    return (
      <div className="min-h-screen flex items-center justify-center bg-slate-50 p-6 text-slate-900 font-bold">
        Verifying household Google session...
      </div>
    );
  }

  const needsReviewCount = transactions.filter((t) => t.needs_review).length;
  const openPinsCount = pins.filter((p) => p.status === "open").length;

  return (
    <div className="min-h-screen flex flex-col bg-slate-50 text-slate-900">
      <Header
        activeUser={activeUser}
        activeTab={activeTab}
        onSelectTab={setActiveTab}
        needsReviewCount={needsReviewCount}
        openPinsCount={openPinsCount}
        linkedBanksCount={plaidItems.length}
        showMobilePins={showMobilePins}
        onToggleMobilePins={() => setShowMobilePins((prev) => !prev)}
        fontScale={fontScale}
        onChangeFontScale={handleChangeFontScale}
        isDemoMode={isDevBypass && !session?.user?.email}
        onSwitchDemoPartner={() =>
          setDemoPartnerIndex((prev) => (prev === 0 ? 1 : 0))
        }
        onSyncPlaid={handleSyncPlaid}
        syncingPlaid={syncingPlaid}
        onConnectBank={() => openPlaidLinkModal()}
        connectingBank={connectingBank}
        onOpenBanksModal={() => setShowBanksModal(true)}
        onOpenContextModal={() => setShowContextModal(true)}
        onSignOut={() => signOut({ callbackUrl: "/login" })}
      />

      {bannerNotice && (
        <div
          role={bannerNoticeType === "error" ? "alert" : "status"}
          className={`border-b-2 text-sm font-bold px-4 py-2.5 text-center ${
            bannerNoticeType === "error"
              ? "bg-rose-100 border-rose-500 text-rose-950"
              : bannerNoticeType === "info"
              ? "bg-sky-100 border-sky-500 text-sky-950"
              : "bg-emerald-100 border-emerald-500 text-emerald-950"
          }`}
        >
          {bannerNotice}
        </div>
      )}

      <div className="flex-1 flex flex-col lg:flex-row min-h-0">
        {activeTab === "chat" && (
          <ThreadSidebar
            threads={threads}
            activeThreadId={activeThread?.id || null}
            onSelectThread={handleSelectThread}
            onCreateThread={handleCreateThread}
          />
        )}

        {activeTab === "chat" && (
          <ChatWorkspace
            threadTitle={activeThread?.title || "New Household Check-In"}
            messages={activeThread?.messages || []}
            presets={settings?.presets || []}
            sending={sending}
            onSendMessage={handleSendMessage}
            onPinInsight={handlePinInsight}
          />
        )}

        {activeTab === "transactions" && (
          <TransactionsTab
            transactions={transactions}
            categories={categories}
            rules={rules}
            onUpdateTransaction={handleUpdateTransaction}
            onCreateRule={handleCreateRule}
            onDeleteRule={handleDeleteRule}
          />
        )}

        {activeTab === "cashflow" && (
          <CashflowBudgetsTab
            cashflow={cashflow}
            accounts={accounts}
            categories={categories}
            onUpdateCategoryBudget={handleUpdateCategoryBudget}
            onCreateCategory={handleCreateCategory}
          />
        )}

        {/* Always visible on xl desktop; toggleable on mobile/tablet so it doesn't crowd the viewport */}
        <div className={`${showMobilePins ? "block" : "hidden"} xl:block`}>
          <PinnedBoard
            pins={pins}
            onCreatePin={handleCreatePin}
            onTogglePin={handleTogglePin}
            onDeletePin={handleDeletePin}
          />
        </div>
      </div>

      {showBanksModal && (
        <ConnectedBanksModal
          items={plaidItems}
          plaidStatus={plaidStatus}
          feedback={modalFeedback}
          onDismissFeedback={() => setModalFeedback(null)}
          onClose={() => {
            setShowBanksModal(false);
            setModalFeedback(null);
          }}
          onConnectNewBank={() => openPlaidLinkModal()}
          onReauthBank={(itemDbId) => openPlaidLinkModal(itemDbId)}
          onUnlinkBank={handleUnlinkBank}
          onPurgeDemoData={handlePurgeDemoData}
          onSeedDemoData={handleSeedDemoData}
          onSyncAll={handleSyncPlaid}
        />
      )}

      {showContextModal && settings && (
        <HouseholdContextModal
          settings={settings}
          onClose={() => setShowContextModal(false)}
          onSave={handleSaveSettings}
        />
      )}
    </div>
  );
}
