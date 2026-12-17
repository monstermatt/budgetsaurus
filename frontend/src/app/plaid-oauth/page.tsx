"use client";

import React, { useEffect, useRef, useState } from "react";
import { useSession } from "next-auth/react";
import { useRouter } from "next/navigation";
import { exchangePlaidPublicToken, syncSinglePlaidItem } from "@/lib/api";

interface SavedPlaidSession {
  link_token: string;
  mode?: "create" | "update";
  item_db_id?: number | null;
}

export default function PlaidOAuthPage() {
  const router = useRouter();
  const { data: session, status } = useSession();
  const startedRef = useRef(false);
  const plaidHandlerRef = useRef<{
    open: () => void;
    destroy?: () => void;
  } | null>(null);
  const [statusText, setStatusText] = useState(
    "Completing your bank OAuth connection with Plaid..."
  );
  const [errorText, setErrorText] = useState<string | null>(null);

  useEffect(() => {
    if (status === "loading" || startedRef.current) return;
    startedRef.current = true;

    const activeUser = {
      name:
        session?.user?.name ||
        session?.user?.email?.split("@")[0] ||
        "Household Partner",
      email: session?.user?.email || "",
    };

    async function finishOAuth() {
      let savedSession: SavedPlaidSession | null = null;
      const rawSession = window.sessionStorage.getItem("plaid_link_session");
      if (rawSession) {
        try {
          savedSession = JSON.parse(rawSession) as SavedPlaidSession;
        } catch {
          savedSession = null;
        }
      }
      if (!savedSession?.link_token) {
        const legacyToken = window.sessionStorage.getItem("plaid_link_token");
        if (legacyToken) {
          savedSession = { link_token: legacyToken, mode: "create", item_db_id: null };
        }
      }

      if (!savedSession?.link_token) {
        setErrorText(
          "No active Plaid Link session found in this browser tab. Please return to the workspace and click Connect Bank again."
        );
        return;
      }

      if (!window.Plaid) {
        await new Promise<void>((resolve, reject) => {
          const script = document.createElement("script");
          script.src =
            "https://cdn.plaid.com/link/v2/stable/link-initialize.js";
          script.async = true;
          script.onload = () => resolve();
          script.onerror = () =>
            reject(new Error("Failed to load Plaid Link script"));
          document.body.appendChild(script);
        });
      }

      if (window.Plaid) {
        const linkMode = savedSession.mode || "create";
        const itemDbId = savedSession.item_db_id ?? null;

        const destroyHandler = () => {
          const existing = plaidHandlerRef.current;
          plaidHandlerRef.current = null;
          try {
            existing?.destroy?.();
          } catch (err) {
            console.warn("Failed to destroy Plaid Link handler:", err);
          }
        };

        destroyHandler();
        const handler = window.Plaid.create({
          token: savedSession.link_token,
          receivedRedirectUri: window.location.href,
          onSuccess: async (public_token, metadata) => {
            try {
              if (linkMode === "update" && itemDbId) {
                setStatusText("Login updated! Re-syncing your bank transactions...");
                await syncSinglePlaidItem(activeUser, itemDbId);
              } else {
                setStatusText(
                  "Exchanging token and syncing initial bank transactions..."
                );
                await exchangePlaidPublicToken(activeUser, {
                  public_token,
                  institution_id: metadata?.institution?.institution_id,
                  institution_name: metadata?.institution?.name || "Linked Bank",
                });
              }
              window.sessionStorage.removeItem("plaid_link_token");
              window.sessionStorage.removeItem("plaid_link_session");
              router.push("/");
            } catch (err) {
              setErrorText(
                `Bank authorization succeeded, but saving/syncing failed: ${
                  (err as Error).message
                }`
              );
            } finally {
              destroyHandler();
            }
          },
          onExit: (err) => {
            window.sessionStorage.removeItem("plaid_link_token");
            window.sessionStorage.removeItem("plaid_link_session");
            destroyHandler();
            if (err) {
              setErrorText(
                err.display_message ||
                  err.error_message ||
                  err.error_code ||
                  "Plaid OAuth exited with an error."
              );
            } else {
              router.push("/");
            }
          },
        });
        plaidHandlerRef.current = handler;
        handler.open();
      }
    }

    finishOAuth().catch((err) => {
      setErrorText(`OAuth completion error: ${(err as Error).message}`);
    });
  }, [router, session, status]);

  useEffect(() => {
    return () => {
      const existing = plaidHandlerRef.current;
      plaidHandlerRef.current = null;
      try {
        existing?.destroy?.();
      } catch {
        // Ignore cleanup errors on unmount
      }
    };
  }, []);

  return (
    <div className="min-h-screen flex items-center justify-center bg-slate-50 p-6">
      <div className="max-w-md w-full p-6 rounded-2xl border-2 border-slate-300 bg-white text-center space-y-4 shadow-md">
        <h1 className="text-xl font-bold text-slate-900">
          Plaid Bank Authorization
        </h1>
        {errorText ? (
          <div className="space-y-4">
            <p className="text-sm font-semibold text-rose-900 bg-rose-50 border border-rose-300 rounded-xl p-3">
              {errorText}
            </p>
            <button
              type="button"
              onClick={() => router.push("/")}
              className="min-h-[42px] px-4 py-2 rounded-xl bg-emerald-800 hover:bg-emerald-900 text-white text-sm font-bold"
            >
              Return to Workspace
            </button>
          </div>
        ) : (
          <p className="text-base text-slate-800">{statusText}</p>
        )}
      </div>
    </div>
  );
}
