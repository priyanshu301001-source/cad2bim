import { useState } from 'react';
import { Eye, EyeOff, Folder, FolderOpen, Box, ChevronRight, ChevronDown } from 'lucide-react';
import type { GeometryData } from '../types/CADTypes';

interface OutlinerProps {
  geometryData: GeometryData | null;
  selectedMeshId: string | null;
  onSelectMesh: (meshId: string | null) => void;
  hiddenGroups: Record<string, boolean>;
  onToggleGroupVisibility: (group: string) => void;
}

export const OutlinerPanel: React.FC<OutlinerProps> = ({
  geometryData,
  selectedMeshId,
  onSelectMesh,
  hiddenGroups,
  onToggleGroupVisibility,
}) => {
  const [expandedGroups, setExpandedGroups] = useState<Record<string, boolean>>({
    Walls: true,
    Doors: true,
    Windows: true,
    Floors: true,
  });

  const toggleExpand = (group: string) => {
    setExpandedGroups((prev) => ({ ...prev, [group]: !prev[group] }));
  };

  if (!geometryData) {
    return (
      <div className="p-4 text-xs text-slate-400 text-center italic">
        Upload a DXF file to view Outliner tree
      </div>
    );
  }

  const groupKeys = Object.keys(geometryData.groups).filter(
    (k) => geometryData.groups[k].length > 0
  );

  return (
    <div className="flex-1 overflow-y-auto p-2 text-xs divide-y divide-slate-100">
      {groupKeys.map((groupName) => {
        const meshIds = geometryData.groups[groupName];
        const isExpanded = !!expandedGroups[groupName];
        const isHidden = !!hiddenGroups[groupName];

        return (
          <div key={groupName} className="py-1">
            <div className="flex items-center justify-between py-1 px-1.5 rounded hover:bg-slate-100 cursor-pointer group">
              <div
                className="flex items-center space-x-1.5 flex-1 font-semibold text-slate-800"
                onClick={() => toggleExpand(groupName)}
              >
                {isExpanded ? (
                  <ChevronDown className="w-3.5 h-3.5 text-slate-500" />
                ) : (
                  <ChevronRight className="w-3.5 h-3.5 text-slate-500" />
                )}
                {isExpanded ? (
                  <FolderOpen className="w-4 h-4 text-amber-500" />
                ) : (
                  <Folder className="w-4 h-4 text-amber-500" />
                )}
                <span>{groupName}</span>
                <span className="text-[10px] text-slate-400 font-normal">
                  ({meshIds.length})
                </span>
              </div>

              <button
                onClick={(e) => {
                  e.stopPropagation();
                  onToggleGroupVisibility(groupName);
                }}
                className="p-1 hover:bg-slate-200 rounded text-slate-500 hover:text-slate-900"
                title={isHidden ? 'Show Group' : 'Hide Group'}
              >
                {isHidden ? (
                  <EyeOff className="w-3.5 h-3.5 text-slate-400" />
                ) : (
                  <Eye className="w-3.5 h-3.5 text-slate-700" />
                )}
              </button>
            </div>

            {isExpanded && !isHidden && (
              <div className="ml-5 pl-2 border-l border-slate-200 space-y-0.5 mt-0.5">
                {meshIds.map((id) => {
                  const item = geometryData.meshes.find((m) => m.id === id);
                  if (!item) return null;
                  const isSelected = selectedMeshId === id;

                  return (
                    <div
                      key={id}
                      onClick={() => onSelectMesh(id)}
                      className={`flex items-center justify-between px-2 py-1 rounded cursor-pointer transition ${
                        isSelected
                          ? 'bg-red-50 text-red-700 font-medium border border-red-200'
                          : 'hover:bg-slate-100 text-slate-600'
                      }`}
                    >
                      <div className="flex items-center space-x-1.5 truncate">
                        <Box className="w-3 h-3 text-slate-400" />
                        <span className="truncate">{item.name}</span>
                      </div>
                      <span className="text-[10px] text-slate-400 font-mono">
                        {item.height.toFixed(1)}m
                      </span>
                    </div>
                  );
                })}
              </div>
            )}
          </div>
        );
      })}
    </div>
  );
};
