import { useState, useEffect, useRef } from 'react';
import { Layers, Folder, AlertCircle, X } from 'lucide-react';

import { API_BASE_URL } from './config';
import { SketchUpHeader } from './components/SketchUpHeader';
import { SketchUpToolbar } from './components/SketchUpToolbar';
import { Viewport3D } from './components/Viewport3D';
import { OutlinerPanel } from './components/OutlinerPanel';
import { TagsPanel } from './components/TagsPanel';
import { MaterialsPanel } from './components/MaterialsPanel';
import { StatusVCBBar } from './components/StatusVCBBar';
import { LayerReviewModal } from './components/LayerReviewModal';
import { ExportModal } from './components/ExportModal';

import type {
  ToolType,
  LayerMapping,
  DXFSummary,
  GeometryData,
  UploadResponse,
  CategoryColors,
} from './types/CADTypes';

const DEFAULT_CATEGORY_COLORS: CategoryColors = {
  Walls: '#d97757',
  Doors: '#8b4513',
  Windows: '#7dd3fc',
  Floors: '#94a3b8',
};

const DEFAULT_WINDOW_OPACITY = 0.45;

// Centered Initial Demo Geometry Data matching architectural category defaults
const DEMO_GEOMETRY: GeometryData = {
  bbox: [-5, -4, -0.15, 5, 4, 2.8],
  total_meshes: 5,
  total_vertices: 40,
  total_faces: 40,
  groups: {
    Walls: ['wall_ext_1', 'wall_int_1'],
    Doors: ['door_1'],
    Windows: ['window_1'],
    Floors: ['floor_1'],
  },
  meshes: [
    {
      id: 'wall_ext_1',
      name: 'Exterior Wall Perimeter',
      group: 'Walls',
      layer_name: 'A-WALL-EXTR',
      color: DEFAULT_CATEGORY_COLORS.Walls,
      height: 2.8,
      bbox: [-5, -4, 0, 5, 4, 2.8],
      vertices: [
        [-5, -4, 0], [5, -4, 0], [5, 4, 0], [-5, 4, 0],
        [-5, -4, 2.8], [5, -4, 2.8], [5, 4, 2.8], [-5, 4, 2.8],
        [-4.8, -3.8, 0], [4.8, -3.8, 0], [4.8, 3.8, 0], [-4.8, 3.8, 0],
        [-4.8, -3.8, 2.8], [4.8, -3.8, 2.8], [4.8, 3.8, 2.8], [-4.8, 3.8, 2.8],
      ],
      faces: [
        [0, 1, 5], [0, 5, 4], [1, 2, 6], [1, 6, 5],
        [2, 3, 7], [2, 7, 6], [3, 0, 4], [3, 4, 7],
        [8, 12, 13], [8, 13, 9], [9, 13, 14], [9, 14, 10],
        [10, 14, 15], [10, 15, 11], [11, 15, 12], [11, 12, 8],
        [4, 5, 13], [4, 13, 12], [5, 6, 14], [5, 14, 13],
        [6, 7, 15], [6, 15, 14], [7, 4, 12], [7, 12, 15],
      ],
    },
    {
      id: 'wall_int_1',
      name: 'Partition Wall',
      group: 'Walls',
      layer_name: 'A-WALL-INTR',
      color: DEFAULT_CATEGORY_COLORS.Walls,
      height: 2.8,
      bbox: [-0.1, -3.8, 0, 0.1, 3.8, 2.8],
      vertices: [
        [-0.1, -3.8, 0], [0.1, -3.8, 0], [0.1, 3.8, 0], [-0.1, 3.8, 0],
        [-0.1, -3.8, 2.8], [0.1, -3.8, 2.8], [0.1, 3.8, 2.8], [-0.1, 3.8, 2.8],
      ],
      faces: [
        [0, 1, 5], [0, 5, 4], [1, 2, 6], [1, 6, 5],
        [2, 3, 7], [2, 7, 6], [3, 0, 4], [3, 4, 7],
      ],
    },
    {
      id: 'door_1',
      name: 'Main Door Opening',
      group: 'Doors',
      layer_name: 'A-DOOR',
      color: DEFAULT_CATEGORY_COLORS.Doors,
      height: 2.1,
      bbox: [-3.0, -4.02, 0, -2.1, -3.78, 2.1],
      vertices: [
        [-3.0, -4.02, 0], [-2.1, -4.02, 0], [-2.1, -3.78, 0], [-3.0, -3.78, 0],
        [-3.0, -4.02, 2.1], [-2.1, -4.02, 2.1], [-2.1, -3.78, 2.1], [-3.0, -3.78, 2.1],
      ],
      faces: [
        [0, 1, 5], [0, 5, 4], [1, 2, 6], [1, 6, 5],
        [2, 3, 7], [2, 7, 6], [3, 0, 4], [3, 4, 7],
      ],
    },
    {
      id: 'window_1',
      name: 'Living Room Window',
      group: 'Windows',
      layer_name: 'A-GLAZ-WNDW',
      color: DEFAULT_CATEGORY_COLORS.Windows,
      opacity: DEFAULT_WINDOW_OPACITY,
      transparent: true,
      height: 1.2,
      bbox: [1.0, -4.02, 0.9, 3.0, -3.78, 2.1],
      vertices: [
        [1.0, -4.02, 0.9], [3.0, -4.02, 0.9], [3.0, -3.78, 0.9], [1.0, -3.78, 0.9],
        [1.0, -4.02, 2.1], [3.0, -4.02, 2.1], [3.0, -3.78, 2.1], [1.0, -3.78, 2.1],
      ],
      faces: [
        [0, 1, 5], [0, 5, 4], [1, 2, 6], [1, 6, 5],
        [2, 3, 7], [2, 7, 6], [3, 0, 4], [3, 4, 7],
      ],
    },
    {
      id: 'floor_1',
      name: 'Base Floor Slab',
      group: 'Floors',
      layer_name: 'A-FLOR-ROOM',
      color: DEFAULT_CATEGORY_COLORS.Floors,
      height: 0.15,
      bbox: [-5.5, -4.5, -0.15, 5.5, 4.5, 0],
      vertices: [
        [-5.5, -4.5, -0.15], [5.5, -4.5, -0.15], [5.5, 4.5, -0.15], [-5.5, 4.5, -0.15],
        [-5.5, -4.5, 0], [5.5, -4.5, 0], [5.5, 4.5, 0], [-5.5, 4.5, 0],
      ],
      faces: [
        [0, 1, 5], [0, 5, 4], [1, 2, 6], [1, 6, 5],
        [2, 3, 7], [2, 7, 6], [3, 0, 4], [3, 4, 7],
        [4, 5, 6], [4, 6, 7],
      ],
    },
  ],
};

const DEMO_SUMMARY: DXFSummary = {
  filename: 'sample_house.dxf',
  units: 'm',
  overall_bbox: [-5, -4, 5, 4],
  width: 10,
  height: 8,
  total_entities: 14,
  layers: [
    { layer_name: 'A-WALL-EXTR', total_count: 2, entity_counts: { LWPOLYLINE: 2 }, closed_polylines: 2, open_polylines: 0, bbox: [-5, -4, 5, 4], bbox_width: 10, bbox_height: 8 },
    { layer_name: 'A-WALL-INTR', total_count: 1, entity_counts: { LINE: 1 }, closed_polylines: 0, open_polylines: 1, bbox: [0, -3.8, 0, 3.8], bbox_width: 0, bbox_height: 7.6 },
    { layer_name: 'A-DOOR', total_count: 2, entity_counts: { LINE: 1, ARC: 1 }, closed_polylines: 0, open_polylines: 1, bbox: [-3, -4, -2.1, -3.1], bbox_width: 0.9, bbox_height: 0.9 },
    { layer_name: 'A-GLAZ-WNDW', total_count: 2, entity_counts: { LINE: 2 }, closed_polylines: 0, open_polylines: 2, bbox: [-2, -4, 3, 4], bbox_width: 5, bbox_height: 8 },
    { layer_name: 'A-FLOR-ROOM', total_count: 2, entity_counts: { LWPOLYLINE: 2 }, closed_polylines: 2, open_polylines: 0, bbox: [-4.8, -3.8, 4.8, 3.8], bbox_width: 9.6, bbox_height: 7.6 },
  ],
};

const DEMO_MAPPINGS: LayerMapping[] = [
  { layer_name: 'A-WALL-EXTR', category: 'wall', subtype: 'exterior', confidence: 0.95, inferred_height: 2.8 },
  { layer_name: 'A-WALL-INTR', category: 'wall', subtype: 'interior', confidence: 0.92, inferred_height: 2.8 },
  { layer_name: 'A-DOOR', category: 'door', subtype: 'swing', confidence: 0.88, inferred_height: 2.1 },
  { layer_name: 'A-GLAZ-WNDW', category: 'window', subtype: 'glass', confidence: 0.89, inferred_height: 1.2 },
  { layer_name: 'A-FLOR-ROOM', category: 'room-boundary', subtype: 'none', confidence: 0.85, inferred_height: 0.15 },
];

export function App() {
  const [filename, setFilename] = useState<string | null>('sample_house.dxf');
  const [summary, setSummary] = useState<DXFSummary | null>(DEMO_SUMMARY);
  const [aiMappings, setAiMappings] = useState<LayerMapping[]>(DEMO_MAPPINGS);
  const [parsedDxf, setParsedDxf] = useState<any>(null);
  const [geometryData, setGeometryData] = useState<GeometryData | null>(DEMO_GEOMETRY);

  const [activeTool, setActiveTool] = useState<ToolType>('select');
  const [selectedMeshId, setSelectedMeshId] = useState<string | null>(null);
  const [hiddenGroups, setHiddenGroups] = useState<Record<string, boolean>>({});

  const [categoryColors, setCategoryColors] = useState<CategoryColors>(DEFAULT_CATEGORY_COLORS);
  const [windowOpacity, setWindowOpacity] = useState<number>(DEFAULT_WINDOW_OPACITY);
  const [zoomTrigger, setZoomTrigger] = useState<number>(1);

  const [vcbText, setVcbText] = useState('Select tool active');
  const [uploadError, setUploadError] = useState<string | null>(null);
  const [isProcessing, setIsProcessing] = useState(false);

  const [isReviewOpen, setIsReviewOpen] = useState(false);
  const [isExportOpen, setIsExportOpen] = useState(false);

  const [rightTab, setRightTab] = useState<'outliner' | 'tags'>('outliner');
  const fileInputRef = useRef<HTMLInputElement>(null);

  // Log vertex count and bounding box whenever 3D geometry changes
  useEffect(() => {
    if (!geometryData) return;
    const totalVertices =
      geometryData.total_vertices ??
      geometryData.meshes.reduce((acc, m) => acc + (m.vertices?.length || 0), 0);
    const totalFaces =
      geometryData.total_faces ??
      geometryData.meshes.reduce((acc, m) => acc + (m.faces?.length || 0), 0);
    console.info('[CAD2BIM] 3D Geometry Loaded:', {
      filename,
      totalMeshes: geometryData.total_meshes,
      totalVertices,
      totalFaces,
      bbox: geometryData.bbox,
    });
  }, [geometryData, filename]);

  // Keyboard Shortcuts for SketchUp Toolbar
  useEffect(() => {
    const handleKeyDown = (e: KeyboardEvent) => {
      if (document.activeElement?.tagName === 'INPUT' || document.activeElement?.tagName === 'SELECT') {
        return;
      }
      const key = e.key.toLowerCase();
      if (key === ' ') { e.preventDefault(); setActiveTool('select'); }
      else if (key === 'p') setActiveTool('pushpull');
      else if (key === 'm') setActiveTool('move');
      else if (key === 'o') setActiveTool('orbit');
      else if (key === 'h') setActiveTool('pan');
      else if (key === 'z') setActiveTool('zoom');
      else if (key === 't') setActiveTool('tape');
      else if (key === 'b') setActiveTool('paint');
    };
    window.addEventListener('keydown', handleKeyDown);
    return () => window.removeEventListener('keydown', handleKeyDown);
  }, []);

  const handleFileUpload = async (file: File) => {
    const lowerName = file.name.trim().toLowerCase();
    setUploadError(null);

    if (lowerName.endsWith('.dxg')) {
      const msg = 'Export as DXF from AutoCAD/LibreCAD first';
      setUploadError(msg);
      setVcbText(msg);
      return;
    }

    if (!lowerName.endsWith('.dxf')) {
      const msg = 'Only .dxf files are supported. Export as DXF from AutoCAD/LibreCAD first.';
      setUploadError(msg);
      setVcbText(msg);
      return;
    }

    setIsProcessing(true);
    setVcbText(`Parsing ${file.name}...`);

    try {
      const formData = new FormData();
      formData.append('file', file);

      const res = await fetch(`${API_BASE_URL}/api/upload`, {
        method: 'POST',
        body: formData,
      });

      const data: UploadResponse = await res.json();
      if (!res.ok || data.error) {
        const msg = data.message || 'Invalid DXF format';
        setUploadError(msg);
        setVcbText(`Upload failed: ${msg}`);
        return;
      }

      setFilename(data.filename);
      setSummary(data.summary);
      setAiMappings(data.ai_mappings);
      setParsedDxf(data.parsed_dxf);
      setGeometryData(data.geometry_data);
      setSelectedMeshId(null);
      setZoomTrigger((n) => n + 1);

      const verts =
        data.geometry_data.total_vertices ??
        data.geometry_data.meshes.reduce((a, m) => a + (m.vertices?.length || 0), 0);
      setVcbText(
        `Loaded ${data.geometry_data.total_meshes} meshes (${verts} vertices) from ${file.name}`
      );
    } catch (err: any) {
      const msg = `Backend Connection Error: Ensure FastAPI backend is running on ${API_BASE_URL}. (${err.message})`;
      setUploadError(msg);
      setVcbText('Backend connection error');
    } finally {
      setIsProcessing(false);
    }
  };

  const handleUpdateMeshHeight = (meshId: string, newHeight: number) => {
    if (!geometryData) return;

    setGeometryData((prev) => {
      if (!prev) return null;
      const updatedMeshes = prev.meshes.map((m) => {
        if (m.id === meshId) {
          const oldH = m.height;
          const newVerts = m.vertices.map((v) => {
            if (Math.abs(v[2] - oldH) < 1e-4 || (oldH <= 0.15 && v[2] > 0)) {
              return [v[0], v[1], newHeight];
            }
            return v;
          });
          return { ...m, height: newHeight, vertices: newVerts };
        }
        return m;
      });
      return { ...prev, meshes: updatedMeshes };
    });
  };

  const handleApplyMappings = async (newMappings: LayerMapping[]) => {
    setAiMappings(newMappings);

    if (parsedDxf) {
      try {
        const res = await fetch(`${API_BASE_URL}/api/extrude`, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({
            parsed_dxf: parsedDxf,
            layer_mappings: newMappings,
          }),
        });

        const data = await res.json();
        if (data.geometry_data) {
          setGeometryData(data.geometry_data);
          setZoomTrigger((n) => n + 1);
          setVcbText('Re-extruded geometry with updated AI layer settings.');
        }
      } catch (err: any) {
        console.error('Extrusion error:', err);
      }
    }
  };

  const handleToggleGroupVisibility = (groupName: string) => {
    setHiddenGroups((prev) => ({ ...prev, [groupName]: !prev[groupName] }));
  };

  const handleChangeCategoryColor = (category: keyof CategoryColors, hex: string) => {
    setCategoryColors((prev) => ({ ...prev, [category]: hex }));
    setVcbText(`Updated ${category} material color to ${hex}`);
  };

  return (
    <div className="flex flex-col h-screen w-screen bg-sketchup-bg overflow-hidden">
      {/* Hidden File Input (.dxf filter; client & server also reject .dxg clearly) */}
      <input
        ref={fileInputRef}
        data-testid="dxf-file-input"
        type="file"
        accept=".dxf"
        className="hidden"
        onChange={(e) => {
          if (e.target.files && e.target.files[0]) {
            handleFileUpload(e.target.files[0]);
            e.target.value = '';
          }
        }}
      />

      {/* Top Header */}
      <SketchUpHeader
        filename={filename}
        summary={summary}
        aiMappings={aiMappings}
        onUploadClick={() => fileInputRef.current?.click()}
        onOpenReview={() => setIsReviewOpen(true)}
        onOpenExport={() => setIsExportOpen(true)}
        isProcessing={isProcessing}
      />

      {/* Upload Validation Error Banner */}
      {uploadError && (
        <div
          role="alert"
          data-testid="upload-error-banner"
          className="bg-red-50 border-b border-red-200 text-red-800 px-4 py-2 text-xs flex items-center justify-between z-20"
        >
          <div className="flex items-center space-x-2 font-medium">
            <AlertCircle className="w-4 h-4 text-red-600 flex-shrink-0" />
            <span>{uploadError}</span>
          </div>
          <button
            type="button"
            onClick={() => setUploadError(null)}
            className="p-0.5 rounded hover:bg-red-100 text-red-600"
            aria-label="Dismiss error"
          >
            <X className="w-4 h-4" />
          </button>
        </div>
      )}

      {/* Main Workspace Area */}
      <div className="flex-1 flex overflow-hidden relative">
        {/* Left Toolbar */}
        <SketchUpToolbar activeTool={activeTool} onSelectTool={setActiveTool} />

        {/* Center 3D Viewport */}
        <Viewport3D
          geometryData={geometryData}
          activeTool={activeTool}
          selectedMeshId={selectedMeshId}
          onSelectMesh={setSelectedMeshId}
          onUpdateMeshHeight={handleUpdateMeshHeight}
          onVCBUpdate={setVcbText}
          hiddenGroups={hiddenGroups}
          categoryColors={categoryColors}
          windowOpacity={windowOpacity}
          zoomTrigger={zoomTrigger}
          onRequestZoomExtents={() => setZoomTrigger((n) => n + 1)}
        />

        {/* Right Side Control Panel */}
        <aside className="w-72 bg-white border-l border-sketchup-border flex flex-col z-10 shadow-sm">
          {/* Panel Header Tabs */}
          <div className="flex border-b border-sketchup-border bg-slate-50 text-xs font-semibold">
            <button
              onClick={() => setRightTab('outliner')}
              className={`flex-1 py-2.5 flex items-center justify-center space-x-1.5 border-b-2 transition ${
                rightTab === 'outliner'
                  ? 'border-red-600 text-red-600 bg-white'
                  : 'border-transparent text-slate-500 hover:text-slate-800'
              }`}
            >
              <Folder className="w-3.5 h-3.5" />
              <span>Outliner Tree</span>
            </button>
            <button
              onClick={() => setRightTab('tags')}
              className={`flex-1 py-2.5 flex items-center justify-center space-x-1.5 border-b-2 transition ${
                rightTab === 'tags'
                  ? 'border-red-600 text-red-600 bg-white'
                  : 'border-transparent text-slate-500 hover:text-slate-800'
              }`}
            >
              <Layers className="w-3.5 h-3.5" />
              <span>Tags / Layers</span>
            </button>
          </div>

          {/* Outliner / Tags Scrollable Area */}
          <div className="flex-1 overflow-y-auto flex flex-col min-h-0">
            {rightTab === 'outliner' ? (
              <OutlinerPanel
                geometryData={geometryData}
                selectedMeshId={selectedMeshId}
                onSelectMesh={setSelectedMeshId}
                hiddenGroups={hiddenGroups}
                onToggleGroupVisibility={handleToggleGroupVisibility}
              />
            ) : (
              <TagsPanel
                summary={summary}
                aiMappings={aiMappings}
                onOpenReview={() => setIsReviewOpen(true)}
              />
            )}
          </div>

          {/* Live Category Color Pickers & Window Transparency Panel */}
          <MaterialsPanel
            colors={categoryColors}
            windowOpacity={windowOpacity}
            onChangeColor={handleChangeCategoryColor}
            onChangeWindowOpacity={setWindowOpacity}
            onResetDefaults={() => {
              setCategoryColors(DEFAULT_CATEGORY_COLORS);
              setWindowOpacity(DEFAULT_WINDOW_OPACITY);
              setVcbText('Reset category colors to defaults');
            }}
          />
        </aside>
      </div>

      {/* Bottom VCB Status Bar */}
      <StatusVCBBar
        activeTool={activeTool}
        vcbText={vcbText}
        onVCBSubmit={(val) => {
          if (selectedMeshId) {
            handleUpdateMeshHeight(selectedMeshId, val);
            setVcbText(`Set height of ${selectedMeshId} to ${val.toFixed(2)}m`);
          }
        }}
      />

      {/* AI Layer Review Modal */}
      <LayerReviewModal
        isOpen={isReviewOpen}
        onClose={() => setIsReviewOpen(false)}
        summary={summary}
        initialMappings={aiMappings}
        onApplyMappings={handleApplyMappings}
      />

      {/* Export Modal */}
      <ExportModal
        isOpen={isExportOpen}
        onClose={() => setIsExportOpen(false)}
        geometryData={geometryData}
        filenameStem={filename || 'sketchup_model'}
        categoryColors={categoryColors}
      />
    </div>
  );
}

export default App;
