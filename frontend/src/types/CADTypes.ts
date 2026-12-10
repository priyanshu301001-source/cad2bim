export type ToolType =
  | 'select'
  | 'pushpull'
  | 'move'
  | 'orbit'
  | 'pan'
  | 'zoom'
  | 'tape'
  | 'paint';

export type LayerCategory =
  | 'wall'
  | 'door'
  | 'window'
  | 'room-boundary'
  | 'furniture'
  | 'annotation'
  | 'other';

export interface CategoryColors {
  Walls: string;
  Doors: string;
  Windows: string;
  Floors: string;
}

export interface LayerMapping {
  layer_name: string;
  category: LayerCategory;
  subtype: string;
  confidence: number;
  inferred_height: number;
  method?: string;
}

export interface LayerSummaryItem {
  layer_name: string;
  total_count: number;
  entity_counts: Record<string, number>;
  block_names?: string[];
  closed_polylines: number;
  open_polylines: number;
  bbox: number[];
  bbox_width: number;
  bbox_height: number;
}

export interface DXFSummary {
  filename: string;
  units: string;
  source_units?: string;
  overall_bbox: number[];
  width: number;
  height: number;
  total_entities: number;
  blocks?: string[];
  layers: LayerSummaryItem[];
}

export interface MeshItem {
  id: string;
  name: string;
  group: 'Walls' | 'Doors' | 'Windows' | 'Floors' | 'Furniture' | 'Other';
  layer_name: string;
  color: string;
  opacity?: number;
  transparent?: boolean;
  vertices: number[][];
  faces: number[][];
  bbox: number[];
  height: number;
  visible?: boolean;
}

export interface GeometryData {
  meshes: MeshItem[];
  groups: Record<string, string[]>;
  grouped_meshes?: Record<string, MeshItem[]>;
  total_meshes: number;
  total_vertices?: number;
  total_faces?: number;
  bbox: number[];
}

export interface UploadResponse {
  error: boolean;
  code?: string;
  message?: string;
  filename: string;
  units: string;
  bbox: number[];
  summary: DXFSummary;
  ai_mappings: LayerMapping[];
  parsed_dxf: any;
  geometry_data: GeometryData;
}
