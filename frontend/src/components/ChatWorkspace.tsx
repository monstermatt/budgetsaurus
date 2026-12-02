"use client";

import React, { useState } from "react";
import { ChatMessage, PresetButton } from "@/lib/api";

interface ChatWorkspaceProps {
  threadTitle: string;
  messages: ChatMessage[];
  presets: PresetButton[];
  sending: boolean;
  onSendMessage: (prompt: string, presetId?: string) => Promise<void>;
  onPinInsight: (message: ChatMessage) => Promise<void>;
}

export function ChatWorkspace({
  threadTitle,
  messages,
  presets,
  sending,
  onSendMessage,
  onPinInsight,
}: ChatWorkspaceProps) {
  const [input, setInput] = useState("");

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!input.trim() || sending) return;
    const text = input.trim();
    setInput("");
    await onSendMessage(text);
  };

  return (
    <main className="flex-1 flex flex-col min-w-0 bg-slate-50">
      {/* Preset One-Click Analysis Bar */}
      <div className="p-4 border-b-2 border-slate-300 bg-white">
        <div className="flex items-center justify-between mb-2.5">
          <span className="text-xs font-bold uppercase tracking-wider text-slate-700">
            One-Click Preset Plaid &amp; Categorization Analyses ({threadTitle})
          </span>
        </div>
        <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-4 gap-2.5">
          {presets.map((preset) => (
            <button
              key={preset.id}
              disabled={sending}
              onClick={() => onSendMessage(preset.prompt, preset.id)}
              className="text-left p-3.5 rounded-xl border-2 border-slate-300 bg-slate-50 hover:bg-emerald-50 hover:border-emerald-700 transition group disabled:opacity-50 shadow-sm"
            >
              <div className="text-sm font-bold text-emerald-900 group-hover:text-emerald-950">
                {preset.label}
              </div>
              <div className="text-xs text-slate-700 line-clamp-2 mt-1 leading-snug">
                {preset.description}
              </div>
            </button>
          ))}
        </div>
      </div>

      {/* Shared Message Feed */}
      <div className="flex-1 overflow-y-auto p-4 sm:p-6 space-y-4">
        {messages.length === 0 ? (
          <div className="max-w-xl mx-auto my-8 sm:my-12 text-center p-6 sm:p-8 rounded-2xl border-2 border-slate-300 bg-white shadow-sm">
            <h3 className="text-lg font-bold text-slate-900">
              Start Your Household Plaid &amp; Budget Check-In
            </h3>
            <p className="text-sm text-slate-700 mt-2 leading-relaxed">
              Tap any of the 4 preset analysis buttons above or ask Gemini to
              triage uncategorized transactions, create merchant rules, or review
              monthly cashflow.
            </p>
          </div>
        ) : (
          messages.map((msg) => {
            const isAssistant = msg.role === "assistant";
            return (
              <div
                key={msg.id}
                className={`rounded-2xl p-4 sm:p-5 border-2 shadow-sm ${
                  isAssistant
                    ? "bg-white border-slate-300"
                    : "bg-indigo-50/90 border-indigo-300 sm:ml-10"
                }`}
              >
                <div className="flex flex-wrap items-center justify-between gap-2.5 mb-3">
                  <div className="flex items-center gap-2.5">
                    <span
                      className={`text-xs font-bold px-3 py-1 rounded-full ${
                        isAssistant
                          ? "bg-emerald-100 text-emerald-950 border border-emerald-400"
                          : "bg-indigo-200 text-indigo-950 border border-indigo-400"
                      }`}
                    >
                      {msg.author_name}
                    </span>
                    <span className="text-xs font-medium text-slate-600">
                      {new Date(msg.created_at).toLocaleTimeString([], {
                        hour: "2-digit",
                        minute: "2-digit",
                      })}
                    </span>
                  </div>

                  <button
                    onClick={() => onPinInsight(msg)}
                    className="min-h-[38px] text-xs font-semibold px-3 py-1.5 rounded-lg bg-white hover:bg-emerald-50 text-slate-900 hover:text-emerald-950 border-2 border-slate-300 hover:border-emerald-700 transition"
                  >
                    + Pin to Action Board
                  </button>
                </div>

                {msg.tool_calls && msg.tool_calls.length > 0 && (
                  <div className="flex flex-wrap gap-2 mb-3">
                    {msg.tool_calls.map((tc, idx) => (
                      <span
                        key={idx}
                        className="text-xs font-mono font-medium px-2.5 py-1 rounded-md bg-slate-100 text-slate-800 border border-slate-300"
                      >
                        Tool: {tc}
                      </span>
                    ))}
                  </div>
                )}

                <div className="text-base text-slate-900 whitespace-pre-wrap leading-relaxed">
                  {msg.content_markdown}
                </div>
              </div>
            );
          })
        )}

        {sending && (
          <div className="rounded-2xl p-5 border-2 border-emerald-500 bg-emerald-50 text-sm font-semibold text-emerald-950 animate-pulse">
            Gemini is querying your local Plaid-synced transactions and analyzing
            your household categories &amp; budget...
          </div>
        )}
      </div>

      {/* Freeform Chat Input */}
      <form
        onSubmit={handleSubmit}
        className="p-3.5 sm:p-4 border-t-2 border-slate-300 bg-white flex flex-col sm:flex-row gap-2.5"
      >
        <input
          type="text"
          value={input}
          onChange={(e) => setInput(e.target.value)}
          disabled={sending}
          placeholder="Ask Gemini to categorize transactions, create merchant rules, or analyze monthly cashflow..."
          className="flex-1 min-h-[46px] text-base bg-white border-2 border-slate-300 rounded-xl px-4 py-2.5 text-slate-900 placeholder-slate-500 focus:border-emerald-700"
        />
        <button
          type="submit"
          disabled={sending || !input.trim()}
          className="min-h-[46px] text-base px-6 py-2.5 rounded-xl bg-emerald-800 hover:bg-emerald-900 text-white font-bold transition disabled:opacity-50"
        >
          Ask Gemini
        </button>
      </form>
    </main>
  );
}
