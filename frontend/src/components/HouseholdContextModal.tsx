"use client";

import React, { useState } from "react";
import { HouseholdSettings, PresetButton } from "@/lib/api";

interface HouseholdContextModalProps {
  settings: HouseholdSettings;
  onClose: () => void;
  onSave: (payload: {
    context_prompt: string;
    presets: PresetButton[];
  }) => Promise<void>;
}

export function HouseholdContextModal({
  settings,
  onClose,
  onSave,
}: HouseholdContextModalProps) {
  const [contextPrompt, setContextPrompt] = useState(settings.context_prompt);
  const [presets, setPresets] = useState<PresetButton[]>(settings.presets);
  const [saving, setSaving] = useState(false);

  const handlePresetChange = (
    index: number,
    field: keyof PresetButton,
    value: string
  ) => {
    setPresets((prev) =>
      prev.map((p, idx) => (idx === index ? { ...p, [field]: value } : p))
    );
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setSaving(true);
    try {
      await onSave({ context_prompt: contextPrompt, presets });
      onClose();
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="fixed inset-0 z-50 bg-slate-900/60 backdrop-blur-sm flex items-center justify-center p-4">
      <div className="bg-white border-2 border-slate-300 rounded-2xl max-w-2xl w-full max-h-[90vh] overflow-y-auto p-5 sm:p-6 space-y-5 shadow-xl">
        <div className="flex items-center justify-between border-b border-slate-200 pb-3">
          <div>
            <h2 className="text-lg font-bold text-slate-900">
              Household Financial Context &amp; Preset Prompts
            </h2>
            <p className="text-xs font-medium text-slate-600">
              Last updated by {settings.updated_by}
            </p>
          </div>
          <button
            onClick={onClose}
            className="min-h-[40px] text-sm font-semibold px-3.5 py-1.5 rounded-lg bg-slate-100 text-slate-900 hover:bg-slate-200 border border-slate-300"
          >
            Close
          </button>
        </div>

        <form onSubmit={handleSubmit} className="space-y-5">
          <div>
            <label className="block text-xs font-bold uppercase tracking-wider text-slate-800 mb-1.5">
              Shared Household System Context (Injected into every Gemini turn)
            </label>
            <textarea
              rows={4}
              value={contextPrompt}
              onChange={(e) => setContextPrompt(e.target.value)}
              className="w-full text-sm bg-white border-2 border-slate-300 rounded-xl p-3 text-slate-900 focus:border-emerald-700"
            />
          </div>

          <div className="space-y-3">
            <label className="block text-xs font-bold uppercase tracking-wider text-slate-800">
              4 One-Click Preset Analysis Buttons
            </label>
            {presets.map((preset, idx) => (
              <div
                key={preset.id}
                className="p-3.5 rounded-xl border-2 border-slate-300 bg-slate-50 space-y-2.5"
              >
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
                  <input
                    type="text"
                    value={preset.label}
                    onChange={(e) =>
                      handlePresetChange(idx, "label", e.target.value)
                    }
                    className="min-h-[40px] text-sm bg-white border-2 border-slate-300 rounded-lg px-3 py-1.5 text-emerald-950 font-bold"
                    placeholder="Button Label"
                  />
                  <input
                    type="text"
                    value={preset.description}
                    onChange={(e) =>
                      handlePresetChange(idx, "description", e.target.value)
                    }
                    className="min-h-[40px] text-sm bg-white border-2 border-slate-300 rounded-lg px-3 py-1.5 text-slate-800"
                    placeholder="Short Description"
                  />
                </div>
                <textarea
                  rows={2}
                  value={preset.prompt}
                  onChange={(e) =>
                    handlePresetChange(idx, "prompt", e.target.value)
                  }
                  className="w-full text-sm bg-white border-2 border-slate-300 rounded-lg p-2.5 text-slate-900"
                />
              </div>
            ))}
          </div>

          <div className="flex justify-end gap-2.5 pt-2">
            <button
              type="button"
              onClick={onClose}
              className="min-h-[44px] text-sm font-semibold px-4 py-2 rounded-xl bg-slate-100 hover:bg-slate-200 text-slate-900 border border-slate-300"
            >
              Cancel
            </button>
            <button
              type="submit"
              disabled={saving}
              className="min-h-[44px] text-sm font-bold px-5 py-2 rounded-xl bg-emerald-800 hover:bg-emerald-900 text-white"
            >
              {saving ? "Saving..." : "Save Household Settings"}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}
