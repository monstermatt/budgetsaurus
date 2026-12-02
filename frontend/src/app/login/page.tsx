"use client";

import React, { Suspense } from "react";
import { signIn } from "next-auth/react";
import { useSearchParams, useRouter } from "next/navigation";

function LoginContent() {
  const searchParams = useSearchParams();
  const router = useRouter();
  const error = searchParams.get("error");
  const isDevBypassEnabled =
    process.env.NEXT_PUBLIC_DEV_BYPASS_AUTH === "true";

  let errorMessage: string | null = null;
  if (error === "AccessDenied") {
    errorMessage =
      "Access Denied: The Google account you selected is not on the 2-person household allowlist (ALLOWED_EMAILS in .env).";
  } else if (error) {
    errorMessage = `Sign-in could not be completed (${error}). Verify that GOOGLE_CLIENT_ID, GOOGLE_CLIENT_SECRET, and NEXTAUTH_URL are configured in .env.`;
  }

  return (
    <div className="min-h-screen flex items-center justify-center bg-slate-50 p-4 sm:p-6">
      <div className="max-w-lg w-full p-6 sm:p-8 rounded-2xl border-2 border-slate-300 bg-white shadow-lg space-y-6">
        <div className="flex items-center gap-3.5">
          <div className="h-12 w-12 shrink-0 rounded-xl bg-emerald-800 text-white flex items-center justify-center font-bold text-xl shadow-sm">
            P
          </div>
          <div>
            <h1 className="text-2xl font-bold text-slate-900">
              Household Budget Analyst
            </h1>
            <p className="text-sm font-medium text-slate-700">
              Private Household Login &bull; Plaid + Gemini
            </p>
          </div>
        </div>

        <p className="text-base text-slate-800 leading-relaxed">
          Sign in with your allowlisted household Google account to access
          shared Plaid bank connections, transaction categorization, monthly
          cashflow budgets, and Gemini check-ins.
        </p>

        {errorMessage && (
          <div
            role="alert"
            className="p-4 rounded-xl border-2 border-rose-500 bg-rose-50 text-rose-950 text-sm font-semibold leading-relaxed"
          >
            {errorMessage}
          </div>
        )}

        <div className="space-y-3 pt-1">
          <button
            type="button"
            onClick={() => signIn("google", { callbackUrl: "/" })}
            className="w-full min-h-[50px] py-3 px-5 rounded-xl bg-emerald-800 hover:bg-emerald-900 text-white text-base font-bold transition shadow-sm flex items-center justify-center gap-3"
          >
            <svg className="w-5 h-5 fill-current" viewBox="0 0 24 24">
              <path d="M21.35 11.1h-9.17v2.73h6.51c-.33 3.81-3.5 5.44-6.5 5.44C8.36 19.27 5 15.65 5 12c0-3.65 3.36-7.27 7.2-7.27 3.09 0 4.9 1.97 4.9 1.97L19 4.72S16.56 2 12.1 2C6.42 2 2.03 6.8 2.03 12c0 5.05 4.13 10 10.22 10 5.35 0 9.25-3.67 9.25-9.09 0-1.15-.15-1.81-.15-1.81Z" />
            </svg>
            <span>Sign in with Google</span>
          </button>

          {isDevBypassEnabled && (
            <button
              type="button"
              onClick={() => router.push("/")}
              className="w-full min-h-[46px] py-2.5 px-4 rounded-xl bg-amber-100 hover:bg-amber-200 text-amber-950 border-2 border-amber-500 text-sm font-bold transition"
            >
              Continue in Local Preview Mode (Dev Bypass Active)
            </button>
          )}
        </div>

        <div className="pt-4 border-t border-slate-200 text-xs text-slate-600 space-y-1">
          <p className="font-semibold text-slate-800">
            Security &amp; Access Notes:
          </p>
          <p>
            Only emails listed in <code className="font-mono">ALLOWED_EMAILS</code>{" "}
            are permitted to sign in. All API requests are verified on the
            server and signed with <code className="font-mono">SHARED_API_SECRET</code>.
          </p>
        </div>
      </div>
    </div>
  );
}

export default function LoginPage() {
  return (
    <Suspense
      fallback={
        <div className="min-h-screen flex items-center justify-center bg-slate-50 text-slate-900 font-bold">
          Loading sign-in page...
        </div>
      }
    >
      <LoginContent />
    </Suspense>
  );
}
