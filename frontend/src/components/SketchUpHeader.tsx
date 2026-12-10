import { Upload, Download, Box, Cpu } from 'lucide-react';
import type { LayerMapping, DXFSummary } from '../types/CADTypes';

interface HeaderProps {
  filename: string | null;
  summary: DXFSummary | null;
  aiMappings: LayerMapping[];
  onUploadClick: () => void;
  onOpenReview: () => void;
  onOpenExport: () => void;
  isProcessing: boolean;
}

export const SketchUpHeader: React.FC<HeaderProps> = ({
  filename,
  summary,
  aiMappings,
  onUploadClick,
  onOpenReview,
  onOpenExport,
  isProcessing,
}) => {
  const lowConfidenceCount = aiMappings.filter((m) => m.confidence < 0.7).length;

  return (
    <header className="h-14 bg-white border-b border-sketchup-border flex items-center justify-between px-4 z-20 shadow-sm">
      <div className="flex items-center space-x-3">
        <div className="w-9 h-9 bg-red-600 rounded flex items-center justify-center text-white font-black text-xl shadow-inner tracking-wider">
          SKP
        </div>
        <div>
          <div className="flex items-center space-x-2">
            <h1 className="font-bold text-slate-900 tracking-tight text-base leading-tight">
              CAD2BIM
            </h1>
            <span className="bg-red-100 text-red-700 text-xs px-2 py-0.5 rounded-full font-semibold border border-red-200">
              SketchUp Format
            </span>
          </div>
          <p className="text-[11px] text-slate-500 whitespace-nowrap leading-tight">2D DXF → 3D SketchUp Model Engine</p>
        </div>
      </div>

      {filename && (
        <div className="hidden md:flex items-center space-x-4 text-xs text-slate-600 bg-slate-50 px-3 py-1.5 rounded-md border border-slate-200">
          <div className="flex items-center space-x-1.5 font-medium text-slate-800">
            <Box className="w-3.5 h-3.5 text-red-500" />
            <span>{filename}</span>
          </div>
          <span className="text-slate-300">|</span>
          <div>
            Layers: <span className="font-semibold text-slate-800">{summary?.layers.length || 0}</span>
          </div>
          <span className="text-slate-300">|</span>
          <div>
            Entities: <span className="font-semibold text-slate-800">{summary?.total_entities || 0}</span>
          </div>
        </div>
      )}

      <div className="flex items-center space-x-2">
        <button
          onClick={onUploadClick}
          disabled={isProcessing}
          className="flex items-center space-x-1.5 bg-slate-900 hover:bg-slate-800 text-white text-xs px-3.5 py-2 rounded-md font-medium transition shadow-sm disabled:opacity-50"
        >
          <Upload className="w-4 h-4" />
          <span>{isProcessing ? 'Parsing DXF...' : 'Upload DXF'}</span>
        </button>

        {aiMappings.length > 0 && (
          <>
            <button
              onClick={onOpenReview}
              className={`flex items-center space-x-1.5 text-xs px-3 py-2 rounded-md font-medium border transition ${
                lowConfidenceCount > 0
                  ? 'bg-amber-50 text-amber-800 border-amber-300 hover:bg-amber-100'
                  : 'bg-white text-slate-700 border-slate-300 hover:bg-slate-50'
              }`}
            >
              <Cpu className="w-4 h-4 text-indigo-600" />
              <span>AI Layers</span>
              {lowConfidenceCount > 0 && (
                <span className="bg-amber-500 text-white text-[10px] px-1.5 py-0.2 rounded-full font-bold">
                  {lowConfidenceCount}
                </span>
              )}
            </button>

            <button
              onClick={onOpenExport}
              className="flex items-center space-x-1.5 bg-red-600 hover:bg-red-700 text-white text-xs px-3.5 py-2 rounded-md font-semibold transition shadow-sm"
            >
              <Download className="w-4 h-4" />
              <span>Export Model</span>
            </button>
          </>
        )}
      </div>
    </header>
  );
};
