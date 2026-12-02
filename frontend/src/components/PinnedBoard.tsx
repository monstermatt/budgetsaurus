"use client";

import React, { useState } from "react";
import { PinnedItem } from "@/lib/api";

interface PinnedBoardProps {
  pins: PinnedItem[];
  onCreatePin: (title: string, notes: string) => Promise<void>;
  onTogglePin: (pinId: number, nextStatus: "open" | "done") => Promise<void>;
  onDeletePin: (pinId: number) => Promise<void>;
}

export function PinnedBoard({
  pins,
  onCreatePin,
  onTogglePin,
  onDeletePin,
}: PinnedBoardProps) {
  const [title, setTitle] = useState("");
  const [notes, setNotes] = useState("");
  const [adding, setAdding] = useState(false);

  const handleAdd = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!title.trim()) return;
    setAdding(true);
    try {
      await onCreatePin(title.trim(), notes.trim());
      setTitle("");
      setNotes("");
    } finally {
      setAdding(false);
    }
  };

  const openPins = pins.filter((p) => p.status === "open");
  const donePins = pins.filter((p) => p.status === "done");

  return (
    <aside className="w-full xl:w-96 border-t-2 xl:border-t-0 xl:border-l-2 border-slate-300 bg-white flex flex-col shrink-0">
      <div className="p-4 border-b border-slate-200">
        <div className="flex items-center justify-between">
          <h2 className="text-sm font-bold uppercase tracking-wider text-slate-800">
            Pinned Household Action Board
          </h2>
          <span className="text-xs font-bold px-2.5 py-1 rounded-full bg-emerald-100 text-emerald-950 border border-emerald-400">
            {openPins.length} Open
          </span>
        </div>

        <form onSubmit={handleAdd} className="mt-3 space-y-2">
          <input
            type="text"
            value={title}
            onChange={(e) => setTitle(e.target.value)}
            placeholder="Pin a household budget action item..."
            className="w-full min-h-[42px] text-sm bg-white border-2 border-slate-300 rounded-lg px-3 py-2 text-slate-900 placeholder-slate-500 focus:border-emerald-700"
          />
          <div className="flex gap-2">
            <input
              type="text"
              value={notes}
              onChange={(e) => setNotes(e.target.value)}
              placeholder="Optional note (e.g., before Dec 1 move)..."
              className="flex-1 min-h-[42px] text-sm bg-white border-2 border-slate-300 rounded-lg px-3 py-2 text-slate-900 placeholder-slate-500 focus:border-emerald-700"
            />
            <button
              type="submit"
              disabled={adding || !title.trim()}
              className="min-h-[42px] text-sm px-4 py-2 rounded-lg bg-emerald-800 hover:bg-emerald-900 text-white font-semibold transition disabled:opacity-50"
            >
              Pin
            </button>
          </div>
        </form>
      </div>

      <div className="flex-1 overflow-y-auto p-4 space-y-3">
        {pins.length === 0 ? (
          <div className="text-sm text-slate-700 p-4 rounded-xl border-2 border-dashed border-slate-300 bg-slate-50">
            No pinned action items yet. Tap &ldquo;Pin to Action Board&rdquo; on
            any Gemini insight or add an item above.
          </div>
        ) : (
          <>
            {openPins.map((pin) => (
              <div
                key={pin.id}
                className="p-3.5 rounded-xl border-2 border-slate-300 bg-slate-50 space-y-2 shadow-sm"
              >
                <div className="flex items-start gap-3">
                  <input
                    type="checkbox"
                    checked={false}
                    onChange={() => onTogglePin(pin.id, "done")}
                    aria-label={`Mark "${pin.title}" as done`}
                    className="mt-1 h-5 w-5 rounded border-2 border-slate-400 text-emerald-800 focus:ring-emerald-700 cursor-pointer"
                  />
                  <div className="flex-1 min-w-0">
                    <p className="text-base font-semibold text-slate-900 leading-snug">
                      {pin.title}
                    </p>
                    {pin.notes && (
                      <p className="text-sm text-slate-700 mt-1">
                        {pin.notes}
                      </p>
                    )}
                    <div className="mt-2 flex items-center justify-between text-xs font-medium text-slate-700">
                      <span>Pinned by {pin.created_by_name}</span>
                      <button
                        onClick={() => onDeletePin(pin.id)}
                        className="text-rose-800 hover:text-rose-950 font-semibold underline"
                      >
                        Remove
                      </button>
                    </div>
                  </div>
                </div>
              </div>
            ))}

            {donePins.length > 0 && (
              <div className="pt-3 border-t-2 border-slate-200 space-y-2.5">
                <div className="text-xs font-bold uppercase tracking-wider text-slate-700">
                  Completed ({donePins.length})
                </div>
                {donePins.map((pin) => (
                  <div
                    key={pin.id}
                    className="p-3 rounded-xl border border-slate-300 bg-slate-100"
                  >
                    <div className="flex items-start gap-3">
                      <input
                        type="checkbox"
                        checked={true}
                        onChange={() => onTogglePin(pin.id, "open")}
                        aria-label={`Reopen "${pin.title}"`}
                        className="mt-1 h-5 w-5 rounded border-slate-400 text-emerald-800 cursor-pointer"
                      />
                      <div className="flex-1 min-w-0">
                        <p className="text-sm line-through text-slate-700">
                          {pin.title}
                        </p>
                        <div className="mt-1.5 flex items-center justify-between text-xs text-slate-700">
                          <span>
                            Done by {pin.completed_by_name || pin.created_by_name}
                          </span>
                          <button
                            onClick={() => onDeletePin(pin.id)}
                            className="text-rose-800 hover:text-rose-950 font-semibold underline"
                          >
                            Remove
                          </button>
                        </div>
                      </div>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </>
        )}
      </div>
    </aside>
  );
}
