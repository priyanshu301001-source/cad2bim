import { useState, useEffect } from 'react';
import type { ToolType } from '../types/CADTypes';

interface StatusVCBProps {
  activeTool: ToolType;
  vcbText: string;
  onVCBSubmit: (value: number) => void;
}

export const StatusVCBBar: React.FC<StatusVCBProps> = ({ activeTool, vcbText, onVCBSubmit }) => {
  const [inputValue, setInputValue] = useState('');

  useEffect(() => {
    setInputValue(vcbText);
  }, [vcbText]);

  const toolPrompts: Record<ToolType, string> = {
    select: 'Select Tool: Click mesh to inspect, spacebar to clear selection.',
    pushpull: 'Push/Pull Tool: Click and drag mesh face vertically to change height.',
    move: 'Move Tool: Click and drag mesh along ground plane.',
    orbit: 'Orbit Tool: Click and drag to orbit 3D view.',
    pan: 'Pan Tool: Click and drag to pan camera.',
    zoom: 'Zoom Tool: Scroll mouse wheel to zoom in/out.',
    tape: 'Tape Measure Tool: Measure distance between vertices.',
    paint: 'Paint Bucket Tool: Apply material colors to selected layer.',
  };

  const handleKeyDown = (e: React.KeyboardEvent<HTMLInputElement>) => {
    if (e.key === 'Enter') {
      const num = parseFloat(inputValue.replace(/[^0-9.]/g, ''));
      if (!isNaN(num) && num > 0) {
        onVCBSubmit(num);
      }
    }
  };

  return (
    <footer className="h-8 bg-slate-900 text-slate-300 border-t border-slate-800 flex items-center justify-between px-3 text-xs z-20">
      <div className="flex items-center space-x-2 truncate">
        <span className="font-bold text-red-400 capitalize">{activeTool}:</span>
        <span className="text-slate-400 truncate">{toolPrompts[activeTool]}</span>
      </div>

      <div className="flex items-center space-x-2 bg-slate-800 border border-slate-700 px-2 py-0.5 rounded shadow-inner">
        <span className="text-[11px] font-semibold text-slate-400 uppercase tracking-wider">
          VCB:
        </span>
        <input
          type="text"
          value={inputValue}
          onChange={(e) => setInputValue(e.target.value)}
          onKeyDown={handleKeyDown}
          placeholder="0.00m"
          className="w-28 bg-slate-900 text-emerald-400 font-mono text-xs px-2 py-0.5 rounded border border-slate-700 focus:outline-none focus:border-red-500 text-right"
        />
      </div>
    </footer>
  );
};
