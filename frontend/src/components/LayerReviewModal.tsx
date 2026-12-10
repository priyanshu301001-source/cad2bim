import React, { useState, useEffect } from 'react';
import { X, Sparkles, AlertTriangle, CheckCircle } from 'lucide-react';
import type { LayerMapping, LayerCategory, DXFSummary } from '../types/CADTypes';

interface ReviewModalProps {
  isOpen: boolean;
  onClose: () => void;
  summary: DXFSummary | null;
  initialMappings: LayerMapping[];
  onApplyMappings: (newMappings: LayerMapping[]) => void;
}

export const LayerReviewModal: React.FC<ReviewModalProps> = ({
  isOpen,
  onClose,
  summary,
  initialMappings,
  onApplyMappings,
}) => {
  const [mappings, setMappings] = useState<LayerMapping[]>(initialMappings);

  useEffect(() => {
    setMappings(initialMappings);
  }, [initialMappings, isOpen]);

  if (!isOpen || !summary) return null;

  const handleCategoryChange = (layerName: string, category: LayerCategory) => {
    setMappings((prev) =>
      prev.map((m) => {
        if (m.layer_name === layerName) {
          let height = m.inferred_height;
          if (category === 'wall') height = 2.8;
          else if (category === 'door') height = 2.1;
          else if (category === 'window') height = 1.2;
          else if (category === 'room-boundary') height = 0.15;
          else height = 0.0;

          return { ...m, category, inferred_height: height, confidence: 1.0 };
        }
        return m;
      })
    );
  };

  const handleHeightChange = (layerName: string, height: number) => {
    setMappings((prev) =>
      prev.map((m) => (m.layer_name === layerName ? { ...m, inferred_height: height } : m))
    );
  };

  const handleSave = () => {
    onApplyMappings(mappings);
    onClose();
  };

  return (
    <div className="fixed inset-0 bg-slate-900/60 backdrop-blur-sm flex items-center justify-center z-50 p-4">
      <div className="bg-white w-full max-w-3xl rounded-xl shadow-2xl overflow-hidden flex flex-col max-h-[85vh] border border-slate-200">
        <div className="bg-slate-900 text-white px-6 py-4 flex items-center justify-between">
          <div className="flex items-center space-x-2">
            <Sparkles className="w-5 h-5 text-indigo-400" />
            <h2 className="font-bold text-base">AI Layer Classification Review</h2>
          </div>
          <button onClick={onClose} className="p-1 hover:bg-slate-800 rounded text-slate-400 hover:text-white">
            <X className="w-5 h-5" />
          </button>
        </div>

        <div className="bg-indigo-50 border-b border-indigo-100 p-4 text-xs text-indigo-900 flex items-start space-x-3">
          <Sparkles className="w-4 h-4 text-indigo-600 mt-0.5 flex-shrink-0" />
          <div>
            Review AI layer classifications below. You can manually reassign categories and adjust extrusion heights. Low-confidence layers are highlighted for verification.
          </div>
        </div>

        <div className="flex-1 overflow-y-auto p-6">
          <table className="w-full text-left text-xs border-collapse">
            <thead>
              <tr className="border-b border-slate-200 text-slate-500 uppercase tracking-wider font-semibold">
                <th className="py-2.5 px-3">Layer Name</th>
                <th className="py-2.5 px-3">Entities</th>
                <th className="py-2.5 px-3">AI Category</th>
                <th className="py-2.5 px-3">Height (m)</th>
                <th className="py-2.5 px-3 text-right">Confidence</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {mappings.map((m) => {
                const layerStats = summary.layers.find((l) => l.layer_name === m.layer_name);
                const isLowConf = m.confidence < 0.7;

                return (
                  <tr key={m.layer_name} className={isLowConf ? 'bg-amber-50/60' : 'hover:bg-slate-50'}>
                    <td className="py-3 px-3 font-semibold text-slate-800">
                      {m.layer_name}
                    </td>
                    <td className="py-3 px-3 text-slate-500 font-mono">
                      {layerStats ? `${layerStats.total_count} (${layerStats.closed_polylines} closed)` : '-'}
                    </td>
                    <td className="py-3 px-3">
                      <select
                        value={m.category}
                        onChange={(e) => handleCategoryChange(m.layer_name, e.target.value as LayerCategory)}
                        className="bg-white border border-slate-300 rounded px-2.5 py-1 text-xs text-slate-800 font-medium focus:ring-2 focus:ring-indigo-500 focus:outline-none"
                      >
                        <option value="wall">Wall</option>
                        <option value="door">Door</option>
                        <option value="window">Window</option>
                        <option value="room-boundary">Room Boundary / Floor</option>
                        <option value="furniture">Furniture</option>
                        <option value="annotation">Annotation / Text</option>
                        <option value="other">Other / Skip</option>
                      </select>
                    </td>
                    <td className="py-3 px-3">
                      <input
                        type="number"
                        step="0.1"
                        min="0"
                        value={m.inferred_height}
                        onChange={(e) => handleHeightChange(m.layer_name, parseFloat(e.target.value) || 0)}
                        className="w-20 bg-white border border-slate-300 rounded px-2 py-1 text-xs text-slate-800 font-mono text-right focus:ring-2 focus:ring-indigo-500"
                      />
                    </td>
                    <td className="py-3 px-3 text-right">
                      {isLowConf ? (
                        <span className="inline-flex items-center space-x-1 bg-amber-100 text-amber-800 text-[10px] font-bold px-2 py-0.5 rounded-full">
                          <AlertTriangle className="w-3 h-3 text-amber-600" />
                          <span>{(m.confidence * 100).toFixed(0)}% Low</span>
                        </span>
                      ) : (
                        <span className="inline-flex items-center space-x-1 bg-emerald-100 text-emerald-800 text-[10px] font-bold px-2 py-0.5 rounded-full">
                          <CheckCircle className="w-3 h-3 text-emerald-600" />
                          <span>{(m.confidence * 100).toFixed(0)}%</span>
                        </span>
                      )}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>

        <div className="bg-slate-50 border-t border-slate-200 px-6 py-4 flex items-center justify-between">
          <div className="text-xs text-slate-500">
            {mappings.filter((m) => m.category === 'wall').length} Wall layers | {mappings.filter((m) => m.category === 'door').length} Door layers
          </div>
          <div className="flex items-center space-x-3">
            <button
              onClick={onClose}
              className="px-4 py-2 text-xs font-semibold text-slate-600 hover:text-slate-800 transition"
            >
              Cancel
            </button>
            <button
              onClick={handleSave}
              className="bg-indigo-600 hover:bg-indigo-700 text-white text-xs px-5 py-2 rounded-md font-semibold transition shadow-sm"
            >
              Apply & Re-Extrude 3D
            </button>
          </div>
        </div>
      </div>
    </div>
  );
};
