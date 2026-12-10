import { useState } from 'react';
import { X, Download, Box, AlertCircle } from 'lucide-react';
import { API_BASE_URL } from '../config';
import type { CategoryColors, GeometryData } from '../types/CADTypes';

interface ExportModalProps {
  isOpen: boolean;
  onClose: () => void;
  geometryData: GeometryData | null;
  filenameStem: string;
  categoryColors?: CategoryColors;
}

export const ExportModal: React.FC<ExportModalProps> = ({
  isOpen,
  onClose,
  geometryData,
  filenameStem,
  categoryColors,
}) => {
  const [, setDownloading] = useState<string | null>(null);
  const [fallbackMessage, setFallbackMessage] = useState<string | null>(null);

  if (!isOpen || !geometryData) return null;

  const handleExport = async (format: 'skp' | 'dae' | 'kmz') => {
    setDownloading(format);
    setFallbackMessage(null);

    const coloredGeometry = categoryColors
      ? {
          ...geometryData,
          meshes: geometryData.meshes.map((m) => ({
            ...m,
            color:
              m.group in categoryColors
                ? categoryColors[m.group as keyof CategoryColors]
                : m.color,
          })),
        }
      : geometryData;

    try {
      const response = await fetch(`${API_BASE_URL}/api/export/${format}`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          geometry_data: coloredGeometry,
          filename_stem: filenameStem.replace(/\.[^/.]+$/, '') || 'sketchup_model',
        }),
      });

      if (!response.ok) {
        throw new Error(`Export failed with HTTP status ${response.status}`);
      }

      const isFallback = response.headers.get('X-Export-Fallback') === 'true';
      const fallbackReason = response.headers.get('X-Export-Fallback-Reason');

      if (isFallback && fallbackReason) {
        setFallbackMessage(fallbackReason);
      }

      const blob = await response.blob();
      const contentDisposition = response.headers.get('Content-Disposition');
      let outName = `${filenameStem}_3d.${format}`;
      if (contentDisposition) {
        const match = contentDisposition.match(/filename="(.+?)"/);
        if (match) outName = match[1];
      }

      const url = window.URL.createObjectURL(blob);
      const link = document.createElement('a');
      link.href = url;
      link.download = outName;
      document.body.appendChild(link);
      link.click();
      document.body.removeChild(link);
      window.URL.revokeObjectURL(url);
    } catch (err: any) {
      alert(`Export error: ${err.message}`);
    } finally {
      setDownloading(null);
    }
  };

  return (
    <div className="fixed inset-0 bg-slate-900/60 backdrop-blur-sm flex items-center justify-center z-50 p-4">
      <div className="bg-white w-full max-w-lg rounded-xl shadow-2xl overflow-hidden border border-slate-200">
        <div className="bg-red-600 text-white px-6 py-4 flex items-center justify-between">
          <div className="flex items-center space-x-2">
            <Box className="w-5 h-5 text-white" />
            <h2 className="font-bold text-base">Export SketchUp Model</h2>
          </div>
          <button onClick={onClose} className="p-1 hover:bg-red-700 rounded text-white">
            <X className="w-5 h-5" />
          </button>
        </div>

        <div className="p-6 space-y-4 text-xs">
          {fallbackMessage && (
            <div className="bg-amber-50 border border-amber-200 rounded-lg p-3 text-amber-900 flex items-start space-x-2.5">
              <AlertCircle className="w-4 h-4 text-amber-600 flex-shrink-0 mt-0.5" />
              <div>
                <div className="font-semibold">Notice: Stabilized SketchUp Export Active</div>
                <div className="text-[11px] text-amber-800 mt-0.5">{fallbackMessage}</div>
              </div>
            </div>
          )}

          <p className="text-slate-600 leading-relaxed">
            Select your preferred SketchUp output format. All exported files preserve layer groupings (Walls, Doors, Windows, Floors) and material colors.
          </p>

          <div className="space-y-3">
            <div
              onClick={() => handleExport('skp')}
              className="p-4 rounded-lg border-2 border-slate-200 hover:border-red-500 hover:bg-red-50/50 cursor-pointer transition flex items-center justify-between group"
            >
              <div className="space-y-0.5">
                <div className="font-bold text-slate-900 group-hover:text-red-600 flex items-center space-x-2">
                  <span>Trimble SketchUp (.skp)</span>
                  <span className="bg-red-100 text-red-700 text-[10px] px-2 py-0.5 rounded-full font-bold">
                    Primary Target
                  </span>
                </div>
                <div className="text-slate-500 text-[11px]">
                  Native SketchUp binary model file (with server-side fallback bridge).
                </div>
              </div>
              <Download className="w-5 h-5 text-slate-400 group-hover:text-red-600" />
            </div>

            <div
              onClick={() => handleExport('kmz')}
              className="p-4 rounded-lg border-2 border-slate-200 hover:border-emerald-500 hover:bg-emerald-50/50 cursor-pointer transition flex items-center justify-between group"
            >
              <div className="space-y-0.5">
                <div className="font-bold text-slate-900 group-hover:text-emerald-600 flex items-center space-x-2">
                  <span>SketchUp Package (.kmz)</span>
                  <span className="bg-emerald-100 text-emerald-700 text-[10px] px-2 py-0.5 rounded-full font-bold">
                    Direct SKP Import
                  </span>
                </div>
                <div className="text-slate-500 text-[11px]">
                  Zipped Collada package for 100% direct drag-and-drop into Trimble SketchUp.
                </div>
              </div>
              <Download className="w-5 h-5 text-slate-400 group-hover:text-emerald-600" />
            </div>

            <div
              onClick={() => handleExport('dae')}
              className="p-4 rounded-lg border-2 border-slate-200 hover:border-blue-500 hover:bg-blue-50/50 cursor-pointer transition flex items-center justify-between group"
            >
              <div className="space-y-0.5">
                <div className="font-bold text-slate-900 group-hover:text-blue-600">
                  Collada 3D (.dae)
                </div>
                <div className="text-slate-500 text-[11px]">
                  Standard 3D Collada file with node hierarchy and materials.
                </div>
              </div>
              <Download className="w-5 h-5 text-slate-400 group-hover:text-blue-600" />
            </div>
          </div>
        </div>

        <div className="bg-slate-50 border-t border-slate-200 px-6 py-3 flex justify-end">
          <button
            onClick={onClose}
            className="px-4 py-2 text-xs font-semibold text-slate-600 hover:text-slate-800 transition"
          >
            Close
          </button>
        </div>
      </div>
    </div>
  );
};
