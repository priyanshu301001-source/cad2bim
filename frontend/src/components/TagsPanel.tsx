import { Tag, Sparkles, AlertCircle } from 'lucide-react';
import type { LayerMapping, DXFSummary } from '../types/CADTypes';

interface TagsPanelProps {
  summary: DXFSummary | null;
  aiMappings: LayerMapping[];
  onOpenReview: () => void;
}

export const TagsPanel: React.FC<TagsPanelProps> = ({ summary, aiMappings, onOpenReview }) => {
  if (!summary || !aiMappings.length) {
    return (
      <div className="p-4 text-xs text-slate-400 text-center italic">
        Upload a DXF file to view Tags & Layers
      </div>
    );
  }

  const mappingDict = new Map(aiMappings.map((m) => [m.layer_name, m]));

  return (
    <div className="flex-1 overflow-y-auto p-2 text-xs space-y-1.5">
      <div className="flex items-center justify-between px-1 mb-2">
        <span className="text-[11px] font-semibold text-slate-500 uppercase tracking-wider">
          AutoCAD Layers ({summary.layers.length})
        </span>
        <button
          onClick={onOpenReview}
          className="text-[11px] text-indigo-600 hover:text-indigo-800 font-semibold flex items-center space-x-1"
        >
          <Sparkles className="w-3 h-3" />
          <span>Edit Tags</span>
        </button>
      </div>

      {summary.layers.map((l) => {
        const mapping = mappingDict.get(l.layer_name);
        const category = mapping?.category || 'other';
        const confidence = mapping?.confidence ?? 1.0;
        const isLowConf = confidence < 0.7;

        return (
          <div
            key={l.layer_name}
            className="flex items-center justify-between p-2 rounded-md bg-slate-50 border border-slate-200 hover:bg-slate-100 transition"
          >
            <div className="flex items-center space-x-2 truncate">
              <Tag className="w-3.5 h-3.5 text-slate-500" />
              <div className="truncate">
                <div className="font-semibold text-slate-800 truncate">{l.layer_name}</div>
                <div className="text-[10px] text-slate-400">
                  {l.total_count} entities ({l.closed_polylines} closed)
                </div>
              </div>
            </div>

            <div className="flex items-center space-x-1.5">
              <span
                className={`text-[10px] font-semibold px-2 py-0.5 rounded capitalize ${
                  category === 'wall'
                    ? 'bg-red-100 text-red-700'
                    : category === 'door'
                    ? 'bg-emerald-100 text-emerald-700'
                    : category === 'window'
                    ? 'bg-cyan-100 text-cyan-700'
                    : category === 'room-boundary'
                    ? 'bg-blue-100 text-blue-700'
                    : 'bg-slate-200 text-slate-700'
                }`}
              >
                {category}
              </span>

              {isLowConf && (
                <span title="Low AI confidence layer">
                  <AlertCircle className="w-3.5 h-3.5 text-amber-500" />
                </span>
              )}
            </div>
          </div>
        );
      })}
    </div>
  );
};
