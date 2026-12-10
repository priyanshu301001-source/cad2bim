import React from 'react';
import { Palette, RotateCcw } from 'lucide-react';
import type { CategoryColors } from '../types/CADTypes';

interface MaterialsPanelProps {
  colors: CategoryColors;
  windowOpacity: number;
  onChangeColor: (category: keyof CategoryColors, hex: string) => void;
  onChangeWindowOpacity: (opacity: number) => void;
  onResetDefaults: () => void;
}

const CATEGORY_ITEMS: { key: keyof CategoryColors; label: string }[] = [
  { key: 'Walls', label: 'Walls' },
  { key: 'Doors', label: 'Doors' },
  { key: 'Windows', label: 'Windows' },
  { key: 'Floors', label: 'Floor' },
];

export const MaterialsPanel: React.FC<MaterialsPanelProps> = ({
  colors,
  windowOpacity,
  onChangeColor,
  onChangeWindowOpacity,
  onResetDefaults,
}) => {
  const transparencyPercent = Math.round((1 - windowOpacity) * 100);

  return (
    <div className="border-t border-sketchup-border bg-slate-50/80 p-3 text-xs space-y-3">
      <div className="flex items-center justify-between">
        <div className="flex items-center space-x-1.5 font-semibold text-slate-800">
          <Palette className="w-3.5 h-3.5 text-red-600" />
          <span>Materials & Colors</span>
        </div>
        <button
          type="button"
          onClick={onResetDefaults}
          title="Reset default category colors"
          className="text-[11px] text-slate-500 hover:text-slate-800 flex items-center space-x-1 px-1.5 py-0.5 rounded hover:bg-slate-200/70 transition"
        >
          <RotateCcw className="w-3 h-3" />
          <span>Reset</span>
        </button>
      </div>

      <div className="grid grid-cols-2 gap-2">
        {CATEGORY_ITEMS.map(({ key, label }) => (
          <label
            key={key}
            className="flex items-center justify-between gap-1 bg-white border border-slate-200 rounded-md px-2 py-1.5 cursor-pointer hover:border-slate-300 transition min-w-0"
          >
            <span className="font-medium text-slate-700 truncate text-[11px]">{label}</span>
            <div className="flex items-center space-x-1 flex-shrink-0">
              <span className="text-[9px] font-mono text-slate-400 uppercase">
                {colors[key]}
              </span>
              <input
                type="color"
                aria-label={`${label} color`}
                data-testid={`color-picker-${key.toLowerCase()}`}
                value={colors[key]}
                onChange={(e) => onChangeColor(key, e.target.value)}
                className="w-4 h-4 rounded border border-slate-300 cursor-pointer p-0 bg-transparent"
              />
            </div>
          </label>
        ))}
      </div>

      <div className="bg-white border border-slate-200 rounded-md px-2.5 py-2 space-y-1.5">
        <div className="flex items-center justify-between text-[11px]">
          <span className="font-medium text-slate-700">Window Transparency</span>
          <span className="font-mono text-slate-500">{transparencyPercent}%</span>
        </div>
        <input
          type="range"
          aria-label="Window Transparency"
          data-testid="window-transparency-slider"
          min={5}
          max={95}
          step={5}
          value={transparencyPercent}
          onChange={(e) => {
            const pct = Number(e.target.value);
            onChangeWindowOpacity(Math.max(0.05, Math.min(0.95, 1 - pct / 100)));
          }}
          className="w-full accent-sky-500 cursor-pointer h-1.5"
        />
      </div>
    </div>
  );
};
