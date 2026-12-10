import {
  MousePointer,
  ArrowUpFromLine,
  Move,
  RotateCcw,
  Hand,
  Search,
  Ruler,
  Paintbrush
} from 'lucide-react';
import type { ToolType } from '../types/CADTypes';

interface ToolbarProps {
  activeTool: ToolType;
  onSelectTool: (tool: ToolType) => void;
}

export const SketchUpToolbar: React.FC<ToolbarProps> = ({ activeTool, onSelectTool }) => {
  const tools: { id: ToolType; label: string; icon: React.ReactNode; shortcut: string }[] = [
    { id: 'select', label: 'Select', icon: <MousePointer className="w-5 h-5" />, shortcut: 'Space' },
    { id: 'pushpull', label: 'Push/Pull', icon: <ArrowUpFromLine className="w-5 h-5 text-red-600" />, shortcut: 'P' },
    { id: 'move', label: 'Move', icon: <Move className="w-5 h-5" />, shortcut: 'M' },
    { id: 'orbit', label: 'Orbit', icon: <RotateCcw className="w-5 h-5" />, shortcut: 'O' },
    { id: 'pan', label: 'Pan', icon: <Hand className="w-5 h-5" />, shortcut: 'H' },
    { id: 'zoom', label: 'Zoom', icon: <Search className="w-5 h-5" />, shortcut: 'Z' },
    { id: 'tape', label: 'Tape Measure', icon: <Ruler className="w-5 h-5" />, shortcut: 'T' },
    { id: 'paint', label: 'Paint Bucket', icon: <Paintbrush className="w-5 h-5" />, shortcut: 'B' },
  ];

  return (
    <aside className="w-14 bg-white border-r border-sketchup-border flex flex-col items-center py-3 space-y-2 z-10 shadow-sm">
      {tools.map((t) => {
        const isActive = activeTool === t.id;
        return (
          <button
            key={t.id}
            onClick={() => onSelectTool(t.id)}
            title={`${t.label} (${t.shortcut})`}
            className={`w-10 h-10 rounded-md flex items-center justify-center transition group relative ${
              isActive
                ? 'bg-red-50 text-red-600 border border-red-200 shadow-sm font-bold'
                : 'text-slate-600 hover:bg-slate-100 hover:text-slate-900'
            }`}
          >
            {t.icon}
            <span className="absolute left-14 bg-slate-900 text-white text-xs px-2 py-1 rounded opacity-0 group-hover:opacity-100 pointer-events-none transition whitespace-nowrap z-30 shadow-md">
              {t.label} <span className="text-slate-400 font-mono">[{t.shortcut}]</span>
            </span>
          </button>
        );
      })}
    </aside>
  );
};
