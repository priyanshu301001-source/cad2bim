import React, { useRef, useState, useMemo, useEffect, useCallback } from 'react';
import { Canvas, useThree, useFrame } from '@react-three/fiber';
import { Grid, Line } from '@react-three/drei';
import * as THREE from 'three';
import { OrbitControls } from 'three/examples/jsm/controls/OrbitControls.js';
import { Maximize2 } from 'lucide-react';
import type { CategoryColors, GeometryData, MeshItem, ToolType } from '../types/CADTypes';

interface ViewportProps {
  geometryData: GeometryData | null;
  activeTool: ToolType;
  selectedMeshId: string | null;
  onSelectMesh: (meshId: string | null) => void;
  onUpdateMeshHeight: (meshId: string, newHeight: number) => void;
  onVCBUpdate: (text: string) => void;
  hiddenGroups: Record<string, boolean>;
  categoryColors: CategoryColors;
  windowOpacity: number;
  zoomTrigger: number;
  onRequestZoomExtents: () => void;
}

const DEFAULT_FALLBACK_COLORS: Record<string, string> = {
  Walls: '#d97757',
  Doors: '#8b4513',
  Windows: '#7dd3fc',
  Floors: '#94a3b8',
  Furniture: '#a16207',
  Other: '#9ca3af',
};

function ensureNonBlackHex(hex: string | undefined, group: string): string {
  const candidate = (hex || '').trim();
  if (!/^#[0-9a-fA-F]{6}$/.test(candidate)) {
    return DEFAULT_FALLBACK_COLORS[group] || '#9ca3af';
  }
  const r = parseInt(candidate.slice(1, 3), 16);
  const g = parseInt(candidate.slice(3, 5), 16);
  const b = parseInt(candidate.slice(5, 7), 16);
  // Prevent pure black / unlit silhouettes
  if (r + g + b < 24) {
    return DEFAULT_FALLBACK_COLORS[group] || '#475569';
  }
  return candidate;
}

// Custom RGB Axes Helper at Origin (SketchUp Red = X, Green = Y, Blue = Z)
const OriginAxes: React.FC = () => {
  return (
    <group position={[0, 0.01, 0]}>
      {/* Red X Axis */}
      <Line points={[[0, 0, 0], [20, 0, 0]]} color="#e74c3c" lineWidth={2.5} />
      {/* Green Y Axis */}
      <Line points={[[0, 0, 0], [0, 0, -20]]} color="#2ecc71" lineWidth={2.5} />
      {/* Blue Z Axis (Up) */}
      <Line points={[[0, 0, 0], [0, 20, 0]]} color="#3498db" lineWidth={2.5} />
    </group>
  );
};

interface CameraOrbitRigProps {
  geometryData: GeometryData | null;
  hiddenGroups: Record<string, boolean>;
  zoomTrigger: number;
  isInteractingMesh: boolean;
}

const CameraOrbitRig: React.FC<CameraOrbitRigProps> = ({
  geometryData,
  hiddenGroups,
  zoomTrigger,
  isInteractingMesh,
}) => {
  const { camera, gl } = useThree();
  const controlsRef = useRef<OrbitControls | null>(null);

  useEffect(() => {
    const controls = new OrbitControls(camera, gl.domElement);
    controls.enableDamping = true;
    controls.dampingFactor = 0.08;
    controls.enableRotate = true;
    controls.enablePan = true;
    controls.enableZoom = true;
    controls.rotateSpeed = 0.85;
    controls.zoomSpeed = 1.0;
    controls.panSpeed = 0.85;
    controls.screenSpacePanning = true;
    controls.minDistance = 0.5;
    controls.maxDistance = 500;
    controls.mouseButtons = {
      LEFT: THREE.MOUSE.ROTATE,
      MIDDLE: THREE.MOUSE.DOLLY,
      RIGHT: THREE.MOUSE.PAN,
    };
    controls.target.set(0, 1.0, 0);
    controls.update();

    controlsRef.current = controls;
    // Expose for inspection/debugging if needed
    (window as any).__CAD2BIM_CONTROLS__ = controls;

    return () => {
      controls.dispose();
      controlsRef.current = null;
    };
  }, [camera, gl]);

  useEffect(() => {
    if (controlsRef.current) {
      controlsRef.current.enabled = !isInteractingMesh;
    }
  }, [isInteractingMesh]);

  const fitCameraToExtents = useCallback(() => {
    const controls = controlsRef.current;
    if (!controls || !geometryData?.meshes?.length) return;

    const box = new THREE.Box3();
    let hasPoint = false;
    for (const mesh of geometryData.meshes) {
      if (hiddenGroups[mesh.group]) continue;
      for (const v of mesh.vertices || []) {
        // CAD (X, Y, Z) -> Three.js (X, Z, -Y)
        box.expandByPoint(new THREE.Vector3(v[0], v[2], -v[1]));
        hasPoint = true;
      }
    }

    if (!hasPoint || box.isEmpty()) return;

    const center = box.getCenter(new THREE.Vector3());
    const size = box.getSize(new THREE.Vector3());
    const maxDim = Math.max(size.x, size.y, size.z, 2.0);

    const persp = camera as THREE.PerspectiveCamera;
    const fovRad = THREE.MathUtils.degToRad(persp.fov || 45);
    const dist = (maxDim / (2 * Math.tan(fovRad / 2))) * 1.45;

    const dir = new THREE.Vector3(0.72, 0.58, 0.82).normalize();
    camera.position.copy(center).addScaledVector(dir, dist);
    persp.near = Math.max(0.05, dist / 1000);
    persp.far = Math.max(2000, dist * 20);
    persp.updateProjectionMatrix();

    controls.target.copy(center);
    controls.update();
  }, [camera, geometryData, hiddenGroups]);

  // Fit on initial mount and whenever zoomTrigger increments
  useEffect(() => {
    fitCameraToExtents();
  }, [zoomTrigger, fitCameraToExtents]);

  // Required by OrbitControls with damping enabled: update every frame
  useFrame(() => {
    controlsRef.current?.update();
  });

  return null;
};

interface ExtrudedMeshComponentProps {
  meshItem: MeshItem;
  material: THREE.MeshStandardMaterial;
  activeTool: ToolType;
  isSelected: boolean;
  onSelect: () => void;
  onHeightChange: (newHeight: number) => void;
  onVCBUpdate: (text: string) => void;
  onDragStateChange: (dragging: boolean) => void;
}

const ExtrudedMeshComponent: React.FC<ExtrudedMeshComponentProps> = ({
  meshItem,
  material,
  activeTool,
  isSelected,
  onSelect,
  onHeightChange,
  onVCBUpdate,
  onDragStateChange,
}) => {
  const [isDragging, setIsDragging] = useState(false);
  const dragStartY = useRef(0);
  const startHeight = useRef(meshItem.height);
  const pointerDownXY = useRef<[number, number]>([0, 0]);

  const geometry = useMemo(() => {
    const geom = new THREE.BufferGeometry();
    const verts = meshItem.vertices || [];
    const faces = meshItem.faces || [];

    const posArray: number[] = [];
    for (const f of faces) {
      if (!f || f.length < 3) continue;
      const v1 = verts[f[0]];
      const v2 = verts[f[1]];
      const v3 = verts[f[2]];
      if (!v1 || !v2 || !v3) continue;

      // Map CAD coords (X, Y, Z) to Three.js Y-up (X, Z, -Y)
      posArray.push(v1[0], v1[2], -v1[1]);
      posArray.push(v2[0], v2[2], -v2[1]);
      posArray.push(v3[0], v3[2], -v3[1]);
    }

    if (posArray.length > 0) {
      geom.setAttribute('position', new THREE.Float32BufferAttribute(posArray, 3));
      geom.computeVertexNormals();
      geom.computeBoundingBox();
      geom.computeBoundingSphere();
    }
    return geom;
  }, [meshItem.vertices, meshItem.faces]);

  useEffect(() => {
    return () => {
      geometry.dispose();
    };
  }, [geometry]);

  const selectionMaterial = useMemo(() => {
    return new THREE.MeshBasicMaterial({
      color: '#0284c7',
      wireframe: true,
      transparent: true,
      opacity: 0.45,
    });
  }, []);

  useEffect(() => {
    return () => {
      selectionMaterial.dispose();
    };
  }, [selectionMaterial]);

  const handlePointerDown = (e: any) => {
    pointerDownXY.current = [e.clientX, e.clientY];
    if (activeTool === 'pushpull') {
      e.stopPropagation();
      setIsDragging(true);
      onDragStateChange(true);
      dragStartY.current = e.clientY;
      startHeight.current = meshItem.height;
      onVCBUpdate(`Push/Pull: ${meshItem.name} | Drag height or enter value in VCB`);
    }
  };

  const handlePointerMove = (e: any) => {
    if (isDragging && activeTool === 'pushpull') {
      const deltaY = (dragStartY.current - e.clientY) * 0.05;
      const newH = Math.max(0.2, startHeight.current + deltaY);
      onHeightChange(newH);
      onVCBUpdate(`Push/Pull Height: ${newH.toFixed(2)}m`);
    }
  };

  const handlePointerUp = (e: any) => {
    if (isDragging) {
      setIsDragging(false);
      onDragStateChange(false);
    } else if (activeTool === 'select') {
      const dist = Math.hypot(
        e.clientX - pointerDownXY.current[0],
        e.clientY - pointerDownXY.current[1]
      );
      // Only select on actual click (not orbit drag)
      if (dist < 5) {
        e.stopPropagation();
        onSelect();
        onVCBUpdate(`Selected: ${meshItem.name} (${meshItem.group}) | Height: ${meshItem.height.toFixed(2)}m`);
      }
    }
  };

  return (
    <group>
      <mesh
        geometry={geometry}
        material={material}
        onPointerDown={handlePointerDown}
        onPointerMove={handlePointerMove}
        onPointerUp={handlePointerUp}
        castShadow={meshItem.group !== 'Windows'}
        receiveShadow
      />
      {isSelected && (
        <mesh geometry={geometry} material={selectionMaterial} scale={[1.002, 1.002, 1.002]} />
      )}
    </group>
  );
};

export const Viewport3D: React.FC<ViewportProps> = ({
  geometryData,
  activeTool,
  selectedMeshId,
  onSelectMesh,
  onUpdateMeshHeight,
  onVCBUpdate,
  hiddenGroups,
  categoryColors,
  windowOpacity,
  zoomTrigger,
  onRequestZoomExtents,
}) => {
  const [isInteractingMesh, setIsInteractingMesh] = useState(false);

  // Create real MeshStandardMaterial instances per category (double-sided, never black)
  const categoryMaterials = useMemo(() => {
    const makeMat = (hex: string, group: string, opacity = 1.0, isGlass = false) =>
      new THREE.MeshStandardMaterial({
        color: new THREE.Color(ensureNonBlackHex(hex, group)),
        roughness: isGlass ? 0.15 : group === 'Doors' ? 0.45 : 0.55,
        metalness: isGlass ? 0.1 : 0.05,
        side: THREE.DoubleSide,
        shadowSide: THREE.DoubleSide,
        transparent: opacity < 0.99,
        opacity,
        depthWrite: opacity >= 0.99,
      });

    return {
      Walls: makeMat(categoryColors.Walls, 'Walls'),
      Doors: makeMat(categoryColors.Doors, 'Doors'),
      Windows: makeMat(categoryColors.Windows, 'Windows', windowOpacity, true),
      Floors: makeMat(categoryColors.Floors, 'Floors'),
      Furniture: makeMat(DEFAULT_FALLBACK_COLORS.Furniture, 'Furniture'),
      Other: makeMat(DEFAULT_FALLBACK_COLORS.Other, 'Other'),
    } as Record<string, THREE.MeshStandardMaterial>;
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  // Update materials live when colors or window transparency change
  useEffect(() => {
    categoryMaterials.Walls.color.set(ensureNonBlackHex(categoryColors.Walls, 'Walls'));
    categoryMaterials.Doors.color.set(ensureNonBlackHex(categoryColors.Doors, 'Doors'));
    categoryMaterials.Floors.color.set(ensureNonBlackHex(categoryColors.Floors, 'Floors'));

    const winMat = categoryMaterials.Windows;
    winMat.color.set(ensureNonBlackHex(categoryColors.Windows, 'Windows'));
    winMat.opacity = windowOpacity;
    winMat.transparent = windowOpacity < 0.99;
    winMat.depthWrite = windowOpacity >= 0.99;
    winMat.needsUpdate = true;
  }, [categoryColors, windowOpacity, categoryMaterials]);

  useEffect(() => {
    return () => {
      Object.values(categoryMaterials).forEach((m) => m.dispose());
    };
  }, [categoryMaterials]);

  const modelStats = useMemo(() => {
    const meshes = geometryData?.meshes || [];
    const totalVertices =
      geometryData?.total_vertices ?? meshes.reduce((acc, m) => acc + (m.vertices?.length || 0), 0);
    const totalFaces =
      geometryData?.total_faces ?? meshes.reduce((acc, m) => acc + (m.faces?.length || 0), 0);
    const bbox = geometryData?.bbox || [0, 0, 0, 0, 0, 0];
    return { totalVertices, totalFaces, bbox };
  }, [geometryData]);

  return (
    <div className="flex-1 h-full w-full relative sketchup-canvas overflow-hidden min-h-[400px]">
      <Canvas
        shadows
        camera={{ position: [14, 11, 16], fov: 45, near: 0.1, far: 2000 }}
        onPointerMissed={() => onSelectMesh(null)}
        onCreated={({ gl }) => {
          gl.outputColorSpace = THREE.SRGBColorSpace;
        }}
      >
        <color attach="background" args={['#eef2f6']} />

        {/* Balanced Lighting: Ambient + Hemisphere + Dual Directional */}
        <ambientLight intensity={0.65} />
        <hemisphereLight args={['#f8fafc', '#94a3b8', 0.7]} />
        <directionalLight
          position={[18, 30, 18]}
          intensity={1.15}
          castShadow
          shadow-mapSize-width={2048}
          shadow-mapSize-height={2048}
          shadow-bias={-0.0005}
          shadow-normalBias={0.02}
        />
        <directionalLight position={[-18, 20, -18]} intensity={0.55} />

        {/* SketchUp RGB Axes & Ground Grid */}
        <OriginAxes />
        <Grid
          position={[0, -0.002, 0]}
          infiniteGrid
          cellSize={1}
          cellThickness={0.5}
          cellColor="#cbd5e1"
          sectionSize={5}
          sectionThickness={1}
          sectionColor="#94a3b8"
          fadeDistance={100}
        />

        {/* 3D Extruded Geometry */}
        {geometryData?.meshes.map((m) => {
          if (hiddenGroups[m.group]) return null;
          const mat = categoryMaterials[m.group] || categoryMaterials.Other;

          return (
            <ExtrudedMeshComponent
              key={m.id}
              meshItem={m}
              material={mat}
              activeTool={activeTool}
              isSelected={selectedMeshId === m.id}
              onSelect={() => onSelectMesh(m.id)}
              onHeightChange={(newH) => onUpdateMeshHeight(m.id, newH)}
              onVCBUpdate={onVCBUpdate}
              onDragStateChange={setIsInteractingMesh}
            />
          );
        })}

        {/* OrbitControls attached to camera + renderer.domElement with damping */}
        <CameraOrbitRig
          geometryData={geometryData}
          hiddenGroups={hiddenGroups}
          zoomTrigger={zoomTrigger}
          isInteractingMesh={isInteractingMesh}
        />
      </Canvas>

      {/* Top-Left Viewport Info Overlay */}
      <div className="absolute top-3 left-3 max-w-[calc(100%-150px)] bg-white/92 backdrop-blur-sm border border-slate-200 rounded-md p-2.5 shadow-sm text-xs space-y-1.5 pointer-events-none z-10">
        <div className="font-semibold text-slate-800 flex items-center space-x-1.5">
          <span className="w-2 h-2 rounded-full bg-emerald-500 animate-pulse"></span>
          <span>SketchUp 3D Viewport</span>
        </div>
        <div className="flex items-center space-x-3 text-[11px] text-slate-600">
          <span className="flex items-center space-x-1">
            <span className="w-2.5 h-0.5 bg-red-500"></span>
            <span>X (Red)</span>
          </span>
          <span className="flex items-center space-x-1">
            <span className="w-2.5 h-0.5 bg-emerald-500"></span>
            <span>Y (Green)</span>
          </span>
          <span className="flex items-center space-x-1">
            <span className="w-2.5 h-0.5 bg-blue-500"></span>
            <span>Z (Blue)</span>
          </span>
        </div>
        <div
          data-testid="viewport-stats"
          className="text-[10px] font-mono text-slate-500 border-t border-slate-200 pt-1"
        >
          Verts: {modelStats.totalVertices} | Faces: {modelStats.totalFaces} | BBox:{' '}
          {modelStats.bbox.length >= 6
            ? `[${modelStats.bbox.slice(0, 3).map((n) => n.toFixed(1)).join(', ')}] → [${modelStats.bbox.slice(3, 6).map((n) => n.toFixed(1)).join(', ')}] m`
            : 'N/A'}
        </div>
      </div>

      {/* Top-Right Zoom Extents */}
      <div className="absolute top-3 right-3 z-10">
        <button
          type="button"
          onClick={onRequestZoomExtents}
          data-testid="zoom-extents-btn"
          className="flex items-center space-x-1.5 bg-white/95 hover:bg-slate-50 text-slate-800 border border-slate-300 px-3 py-1.5 rounded-md text-xs font-semibold shadow-sm transition cursor-pointer"
          title="Fit entire 3D model in viewport"
        >
          <Maximize2 className="w-3.5 h-3.5 text-red-600" />
          <span>Zoom Extents</span>
        </button>
      </div>

      {/* Bottom-Right Controls Hint */}
      <div className="absolute bottom-3 right-3 bg-white/88 backdrop-blur-sm border border-slate-200 rounded px-2 py-1 text-[10px] text-slate-600 pointer-events-none z-10 shadow-sm">
        Left drag: Orbit | Right drag: Pan | Wheel: Zoom
      </div>
    </div>
  );
};
