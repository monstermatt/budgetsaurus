"use client";

import React, { useState } from "react";
import { ThreadSummary } from "@/lib/api";

interface ThreadSidebarProps {
  threads: ThreadSummary[];
  activeThreadId: number | null;
  onSelectThread: (threadId: number) => void;
  onCreateThread: (title: string) => Promise<void>;
}

export function ThreadSidebar({
  threads,
  activeThreadId,
  onSelectThread,
  onCreateThread,
}: ThreadSidebarProps) {
  const [newTitle, setNewTitle] = useState("");
  const [creating, setCreating] = useState(false);
  const [mobileExpanded, setMobileExpanded] = useState(false);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    const title =
      newTitle.trim() ||
      `Budget Check-In (${new Date().toLocaleDateString("en-US", {
        month: "short",
        day: "numeric",
      })})`;
    setCreating(true);
    try {
      await onCreateThread(title);
      setNewTitle("");
      setMobileExpanded(false);
    } finally {
      setCreating(false);
    }
  };

  const activeThreadObj = threads.find((t) => t.id === activeThreadId);

  return (
    <aside className="w-full lg:w-80 border-b-2 lg:border-b-0 lg:border-r-2 border-slate-300 bg-white flex flex-col shrink-0">
      {/* Mobile Accordion Header */}
      <div className="p-4 border-b border-slate-200 flex items-center justify-between lg:block">
        <div>
          <h2 className="text-sm font-bold uppercase tracking-wider text-slate-800">
            Shared Check-In Threads
          </h2>
          {activeThreadObj && (
            <p className="text-xs text-slate-600 lg:hidden mt-0.5">
              Active: <strong className="text-slate-900">{activeThreadObj.title}</strong>
            </p>
          )}
        </div>

        <button
          type="button"
          onClick={() => setMobileExpanded((prev) => !prev)}
          className="lg:hidden min-h-[40px] px-3 py-1.5 rounded-lg border-2 border-slate-300 bg-slate-100 text-sm font-semibold text-slate-900"
        >
          {mobileExpanded ? "Hide Threads" : `Switch Thread (${threads.length})`}
        </button>

        <form onSubmit={handleSubmit} className="hidden lg:flex gap-2 mt-3">
          <input
            type="text"
            value={newTitle}
            onChange={(e) => setNewTitle(e.target.value)}
            placeholder="New check-in topic..."
            className="flex-1 min-h-[42px] text-sm bg-white border-2 border-slate-300 rounded-lg px-3 py-2 text-slate-900 placeholder-slate-500 focus:border-emerald-700"
          />
          <button
            type="submit"
            disabled={creating}
            className="min-h-[42px] text-sm px-3.5 py-2 rounded-lg bg-emerald-800 hover:bg-emerald-900 text-white font-semibold transition disabled:opacity-50"
          >
            + New
          </button>
        </form>
      </div>

      {/* Thread List (Always visible on desktop, collapsible on mobile) */}
      <div
        className={`${
          mobileExpanded ? "block" : "hidden"
        } lg:block flex-1 overflow-y-auto divide-y divide-slate-200 max-h-72 lg:max-h-none`}
      >
        <form onSubmit={handleSubmit} className="flex lg:hidden gap-2 p-3 bg-slate-50">
          <input
            type="text"
            value={newTitle}
            onChange={(e) => setNewTitle(e.target.value)}
            placeholder="New check-in topic..."
            className="flex-1 min-h-[42px] text-sm bg-white border-2 border-slate-300 rounded-lg px-3 py-2 text-slate-900 placeholder-slate-500"
          />
          <button
            type="submit"
            disabled={creating}
            className="min-h-[42px] text-sm px-4 py-2 rounded-lg bg-emerald-800 text-white font-semibold"
          >
            + New
          </button>
        </form>

        {threads.length === 0 ? (
          <div className="p-4 text-sm text-slate-700">
            No shared threads yet. Start a new budget check-in above or tap a
            preset button!
          </div>
        ) : (
          threads.map((t) => {
            const isActive = t.id === activeThreadId;
            return (
              <button
                key={t.id}
                onClick={() => {
                  onSelectThread(t.id);
                  setMobileExpanded(false);
                }}
                className={`w-full text-left p-4 transition ${
                  isActive
                    ? "bg-emerald-50 border-l-4 border-emerald-800"
                    : "hover:bg-slate-100"
                }`}
              >
                <div className="text-base font-bold text-slate-900 truncate">
                  {t.title}
                </div>
                <div className="mt-1 flex items-center justify-between text-xs font-medium text-slate-700">
                  <span>Started by {t.created_by_name}</span>
                  <span className="px-2 py-0.5 rounded bg-slate-200 text-slate-900 font-semibold">
                    {t.message_count} msgs
                  </span>
                </div>
              </button>
            );
          })
        )}
      </div>
    </aside>
  );
}
