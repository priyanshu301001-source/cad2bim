import math
import logging
from typing import Dict, List, Any, Tuple, Optional
import numpy as np
import shapely
from shapely.geometry import LineString, Polygon, MultiPolygon, GeometryCollection, Point
from shapely.geometry.polygon import orient
from shapely.ops import unary_union

from app.classifier import classify_block_name

logger = logging.getLogger("cad2bim.geometry")

DEFAULT_WALL_THICKNESS = 0.20  # 20cm default wall thickness
DEFAULT_WALL_HEIGHT = 2.80     # 2.8m default wall height
DEFAULT_DOOR_HEIGHT = 2.10     # 2.1m door opening height (0 -> 2.1m)
DEFAULT_WINDOW_SILL = 0.90     # 0.9m window sill
DEFAULT_WINDOW_HEAD = 2.10     # 2.1m window head
DEFAULT_WINDOW_HEIGHT = DEFAULT_WINDOW_HEAD - DEFAULT_WINDOW_SILL  # 1.2m

# Non-black architectural default colors per category
CATEGORY_DEFAULT_COLORS = {
    "Walls": "#d97757",      # Warm terracotta / brick
    "Doors": "#8b4513",      # Brown timber
    "Windows": "#7dd3fc",    # Light-blue translucent glass
    "Floors": "#94a3b8",     # Slate concrete
    "Furniture": "#a16207",  # Warm oak
    "Other": "#9ca3af",      # Neutral gray
}


def build_3d_geometry(parsed_dxf: Dict[str, Any], layer_mappings: List[Dict[str, Any]]) -> Dict[str, Any]:
    """
    Takes parsed DXF geometry + layer/block classifications and generates
    3D extruded meshes grouped by category (Walls, Doors, Windows, Floors).
    Cuts door (0..2.1m) and window (0.9..2.1m) openings in walls and places
    frame/panel meshes inside each opening.
    """
    mapping_dict = {m["layer_name"]: m for m in layer_mappings}
    extracted_layers = parsed_dxf.get("layers", {})

    meshes: List[Dict[str, Any]] = []
    groups: Dict[str, List[str]] = {
        "Walls": [],
        "Doors": [],
        "Windows": [],
        "Floors": [],
        "Furniture": [],
        "Other": [],
    }

    # Bucket entities by resolved category (layer mapping first, block-name override for generic layers)
    wall_entities_by_group: Dict[Tuple[str, float], List[Dict[str, Any]]] = {}
    door_entities: List[Tuple[str, Dict[str, Any]]] = []
    window_entities: List[Tuple[str, Dict[str, Any]]] = []
    floor_entities: List[Tuple[str, Dict[str, Any]]] = []

    for layer_name, layer_data in extracted_layers.items():
        mapping = mapping_dict.get(layer_name, {})
        layer_category = mapping.get("category", "other")
        height = float(mapping.get("inferred_height", DEFAULT_WALL_HEIGHT) or DEFAULT_WALL_HEIGHT)
        if height <= 0:
            height = DEFAULT_WALL_HEIGHT

        for entity in layer_data.get("entities", []):
            if entity.get("type") == "TEXT":
                continue

            eff_category = layer_category
            if layer_category in ("other", "annotation") and entity.get("block_name"):
                block_cat = classify_block_name(entity.get("block_name"))
                if block_cat:
                    eff_category = block_cat

            if eff_category == "wall":
                wall_entities_by_group.setdefault((layer_name, height), []).append(entity)
            elif eff_category == "door":
                door_entities.append((layer_name, entity))
            elif eff_category == "window":
                window_entities.append((layer_name, entity))
            elif eff_category == "room-boundary":
                floor_entities.append((layer_name, entity))

    # Step 1: Build 2D wall footprints per (layer_name, height)
    wall_parts: List[Tuple[str, float, Polygon]] = []
    for (layer_name, height), entities in wall_entities_by_group.items():
        poly_union = _entities_to_wall_union(entities)
        if poly_union and not poly_union.is_empty:
            for p in _iter_polygons(poly_union):
                if p.area > 1e-4:
                    wall_parts.append((layer_name, height, p))

    all_walls_union = unary_union([p for _, _, p in wall_parts]) if wall_parts else Polygon()

    # Step 2: Extract structured Door and Window openings (and cut shapes)
    door_openings = _extract_openings(door_entities, "door", all_walls_union)
    window_openings = _extract_openings(window_entities, "window", all_walls_union)

    door_cutters_all = [op["cutter"] for op in door_openings if op.get("cutter") is not None]
    window_cutters_all = [op["cutter"] for op in window_openings if op.get("cutter") is not None]

    mesh_id_counter = 1

    # Step 3: Extrude Walls with vertical Z-band cuts for doors (0..2.1m) and windows (0.9..2.1m)
    for layer_name, height, wall_poly in wall_parts:
        local_door_cuts = [c for c in door_cutters_all if wall_poly.intersects(c)]
        local_window_cuts = [c for c in window_cutters_all if wall_poly.intersects(c)]

        door_cut_union = unary_union(local_door_cuts) if local_door_cuts else None
        window_cut_union = unary_union(local_window_cuts) if local_window_cuts else None

        band_meshes: List[Dict[str, Any]] = []

        if door_cut_union is None and window_cut_union is None:
            band_meshes.extend(_extrude_any_geometry(wall_poly, 0.0, height))
        else:
            # Band 1: 0.0 -> 0.9m (doors cut, window sill remains solid)
            z_sill = min(height, DEFAULT_WINDOW_SILL)
            if z_sill > 1e-3:
                band1_geom = wall_poly.difference(door_cut_union) if door_cut_union else wall_poly
                band_meshes.extend(_extrude_any_geometry(band1_geom, 0.0, z_sill))

            # Band 2: 0.9m -> 2.1m (both doors and windows cut)
            z_head = min(height, DEFAULT_WINDOW_HEAD)
            if z_head > z_sill + 1e-3:
                both_cuts = unary_union([g for g in (door_cut_union, window_cut_union) if g is not None])
                band2_geom = wall_poly.difference(both_cuts) if both_cuts else wall_poly
                band_meshes.extend(_extrude_any_geometry(band2_geom, z_sill, z_head))

            # Band 3: 2.1m -> wall height (solid lintel/header above doors and windows)
            if height > z_head + 1e-3:
                band_meshes.extend(_extrude_any_geometry(wall_poly, z_head, height))

        merged = _merge_mesh_parts(band_meshes)
        if merged:
            mesh_item = {
                "id": f"mesh_{mesh_id_counter}",
                "name": f"Wall_{mesh_id_counter}",
                "group": "Walls",
                "layer_name": layer_name,
                "color": CATEGORY_DEFAULT_COLORS["Walls"],
                "opacity": 1.0,
                "transparent": False,
                "vertices": merged["vertices"],
                "faces": merged["faces"],
                "bbox": merged["bbox"],
                "height": height,
            }
            meshes.append(mesh_item)
            groups["Walls"].append(mesh_item["id"])
            mesh_id_counter += 1

    # Step 4: Generate Door Frame + Panel Meshes (brown, 0..2.1m)
    for op in door_openings:
        mesh_data = _build_opening_frame_panel_mesh(
            op,
            category="door",
            min_z=0.0,
            max_z=DEFAULT_DOOR_HEIGHT,
        )
        if mesh_data:
            mesh_item = {
                "id": f"mesh_{mesh_id_counter}",
                "name": f"Door_{mesh_id_counter}",
                "group": "Doors",
                "layer_name": op["layer_name"],
                "color": CATEGORY_DEFAULT_COLORS["Doors"],
                "opacity": 1.0,
                "transparent": False,
                "vertices": mesh_data["vertices"],
                "faces": mesh_data["faces"],
                "bbox": mesh_data["bbox"],
                "height": DEFAULT_DOOR_HEIGHT,
            }
            meshes.append(mesh_item)
            groups["Doors"].append(mesh_item["id"])
            mesh_id_counter += 1

    # Step 5: Generate Window Frame + Glass Pane Meshes (light-blue translucent, 0.9..2.1m)
    for op in window_openings:
        mesh_data = _build_opening_frame_panel_mesh(
            op,
            category="window",
            min_z=DEFAULT_WINDOW_SILL,
            max_z=DEFAULT_WINDOW_HEAD,
        )
        if mesh_data:
            mesh_item = {
                "id": f"mesh_{mesh_id_counter}",
                "name": f"Window_{mesh_id_counter}",
                "group": "Windows",
                "layer_name": op["layer_name"],
                "color": CATEGORY_DEFAULT_COLORS["Windows"],
                "opacity": 0.45,
                "transparent": True,
                "vertices": mesh_data["vertices"],
                "faces": mesh_data["faces"],
                "bbox": mesh_data["bbox"],
                "height": DEFAULT_WINDOW_HEIGHT,
            }
            meshes.append(mesh_item)
            groups["Windows"].append(mesh_item["id"])
            mesh_id_counter += 1

    # Step 6: Process Floor Slabs
    for layer_name, entity in floor_entities:
        poly_2d = _entity_to_2d_polygon(entity, default_thickness=0.0)
        if poly_2d and not poly_2d.is_empty:
            for p in _iter_polygons(poly_2d):
                mesh_data = _extrude_polygon_to_3d(p, min_z=-0.15, max_z=0.0)
                if mesh_data:
                    mesh_item = {
                        "id": f"mesh_{mesh_id_counter}",
                        "name": f"Floor_{mesh_id_counter}",
                        "group": "Floors",
                        "layer_name": layer_name,
                        "color": CATEGORY_DEFAULT_COLORS["Floors"],
                        "opacity": 1.0,
                        "transparent": False,
                        "vertices": mesh_data["vertices"],
                        "faces": mesh_data["faces"],
                        "bbox": mesh_data["bbox"],
                        "height": 0.15,
                    }
                    meshes.append(mesh_item)
                    groups["Floors"].append(mesh_item["id"])
                    mesh_id_counter += 1

    # Fallback base floor slab if no room boundaries were provided
    if not groups["Floors"] and parsed_dxf.get("bbox"):
        gbx = parsed_dxf["bbox"]
        min_x, min_y, max_x, max_y = gbx
        padding = 0.5
        slab_poly = Polygon([
            (min_x - padding, min_y - padding),
            (max_x + padding, min_y - padding),
            (max_x + padding, max_y + padding),
            (min_x - padding, max_y + padding),
        ])
        mesh_data = _extrude_polygon_to_3d(slab_poly, min_z=-0.15, max_z=0.0)
        if mesh_data:
            mesh_item = {
                "id": "mesh_floor_base",
                "name": "Base_Floor_Slab",
                "group": "Floors",
                "layer_name": "FLOOR_BASE",
                "color": CATEGORY_DEFAULT_COLORS["Floors"],
                "opacity": 1.0,
                "transparent": False,
                "vertices": mesh_data["vertices"],
                "faces": mesh_data["faces"],
                "bbox": mesh_data["bbox"],
                "height": 0.15,
            }
            meshes.append(mesh_item)
            groups["Floors"].append(mesh_item["id"])

    # Compute overall 3D bbox, vertex count, and face count
    total_vertices = sum(len(m["vertices"]) for m in meshes)
    total_faces = sum(len(m["faces"]) for m in meshes)
    bbox_3d = _compute_overall_3d_bbox(meshes, parsed_dxf.get("bbox"))

    grouped_meshes = {
        "walls": [m for m in meshes if m["group"] == "Walls"],
        "doors": [m for m in meshes if m["group"] == "Doors"],
        "windows": [m for m in meshes if m["group"] == "Windows"],
        "floors": [m for m in meshes if m["group"] == "Floors"],
    }

    logger.info(
        f"3D Geometry Summary: meshes={len(meshes)}, vertices={total_vertices}, "
        f"faces={total_faces}, bbox_3d={bbox_3d}"
    )

    return {
        "meshes": meshes,
        "groups": groups,
        "grouped_meshes": grouped_meshes,
        "total_meshes": len(meshes),
        "total_vertices": total_vertices,
        "total_faces": total_faces,
        "bbox": bbox_3d,
    }


def _entities_to_wall_union(entities: List[Dict[str, Any]]) -> Any:
    """
    Converts wall entities (lines, open polylines, closed polylines) into a clean
    2D wall footprint union, properly handling nested outer/inner wall loops.
    """
    line_polys: List[Polygon] = []
    thin_closed_polys: List[Polygon] = []
    large_closed_loops: List[Tuple[Polygon, List[Tuple[float, float]]]] = []

    for ent in entities:
        etype = ent.get("type")
        if etype == "LINE":
            pts = ent.get("points", [])
            if len(pts) >= 2:
                ls = LineString(pts)
                if ls.length > 1e-4:
                    line_polys.append(ls.buffer(DEFAULT_WALL_THICKNESS / 2.0, cap_style=2, join_style=2))
        elif etype == "POLYLINE":
            pts = ent.get("points", [])
            is_closed = bool(ent.get("is_closed", False))
            if is_closed and len(pts) >= 3:
                try:
                    poly = Polygon(pts)
                    if not poly.is_valid:
                        poly = poly.buffer(0)
                    if isinstance(poly, Polygon) and poly.area > 1e-4:
                        mrr = poly.minimum_rotated_rectangle
                        coords = list(mrr.exterior.coords)
                        e1 = math.hypot(coords[1][0] - coords[0][0], coords[1][1] - coords[0][1])
                        e2 = math.hypot(coords[2][0] - coords[1][0], coords[2][1] - coords[1][1])
                        minor_dim = min(e1, e2)
                        if minor_dim <= 0.65:
                            thin_closed_polys.append(poly)
                        else:
                            large_closed_loops.append((poly, pts))
                        continue
                except Exception:
                    pass
            if len(pts) >= 2:
                ls = LineString(pts)
                if ls.length > 1e-4:
                    line_polys.append(ls.buffer(DEFAULT_WALL_THICKNESS / 2.0, cap_style=2, join_style=2))
        elif etype in ("CIRCLE", "ARC"):
            p = _entity_to_2d_polygon(ent, default_thickness=DEFAULT_WALL_THICKNESS)
            if p and not p.is_empty:
                line_polys.append(p)

    # Resolve nested large closed loops (e.g., outer 10x8 + inner 9.6x7.6 -> hollow 0.2m wall ring)
    loop_polys: List[Any] = []
    used_indices: set[int] = set()
    # Sort descending by area so outer shells come first
    sorted_loops = sorted(enumerate(large_closed_loops), key=lambda item: item[1][0].area, reverse=True)

    for i, (outer_poly, outer_pts) in sorted_loops:
        if i in used_indices:
            continue
        inner_holes = []
        for j, (inner_poly, _) in sorted_loops:
            if j == i or j in used_indices:
                continue
            if outer_poly.buffer(1e-3).contains(inner_poly) and inner_poly.area > 0.15 * outer_poly.area:
                inner_holes.append(inner_poly)
                used_indices.add(j)

        used_indices.add(i)
        if inner_holes:
            ring_poly = outer_poly.difference(unary_union(inner_holes))
            loop_polys.append(ring_poly)
        else:
            # Single large closed loop without inner offset -> buffer perimeter line into wall thickness
            closed_pts = list(outer_pts) + [outer_pts[0]]
            ls = LineString(closed_pts)
            loop_polys.append(ls.buffer(DEFAULT_WALL_THICKNESS / 2.0, cap_style=2, join_style=2))

    all_geoms = line_polys + thin_closed_polys + loop_polys
    if not all_geoms:
        return Polygon()
    return unary_union(all_geoms)


def _extract_openings(
    entities_with_layer: List[Tuple[str, Dict[str, Any]]],
    category: str,
    all_walls_union: Any,
) -> List[Dict[str, Any]]:
    """
    Converts door/window entities (including INSERT block groups and line/arc pairs)
    into structured opening definitions with wall cutters and local frame axes.
    """
    # Separate INSERT-grouped entities from standalone entities
    by_insert: Dict[str, List[Tuple[str, Dict[str, Any]]]] = {}
    standalone: List[Tuple[str, Dict[str, Any]]] = []

    for layer_name, ent in entities_with_layer:
        ins_id = ent.get("insert_id")
        if ins_id:
            by_insert.setdefault(ins_id, []).append((layer_name, ent))
        else:
            standalone.append((layer_name, ent))

    openings: List[Dict[str, Any]] = []

    # 1. Standalone entities: filter out 2D door swing arcs that pair with a door leaf line
    leaf_lines: List[Tuple[Tuple[float, float], Tuple[float, float]]] = []
    for _, ent in standalone:
        if ent.get("type") == "LINE" and len(ent.get("points", [])) == 2:
            p0, p1 = ent["points"]
            leaf_lines.append((p0, p1))
        elif ent.get("type") == "POLYLINE" and len(ent.get("points", [])) >= 2:
            pts = ent["points"]
            leaf_lines.append((pts[0], pts[-1]))

    for layer_name, ent in standalone:
        etype = ent.get("type")
        if category == "door" and etype == "ARC":
            if _is_door_swing_arc(ent, leaf_lines):
                continue
            # Fallback if door only has an arc: turn hinge->start into leaf segment
            c = ent.get("center", (0.0, 0.0))
            r = float(ent.get("radius", 0.9))
            sa = math.radians(float(ent.get("start_angle", 0.0)))
            p_start = (c[0] + r * math.cos(sa), c[1] + r * math.sin(sa))
            seg = (c, p_start)
            op = _segment_to_opening(seg[0], seg[1], layer_name, all_walls_union)
            if op:
                openings.append(op)
            continue

        op = _entity_to_opening(ent, layer_name, all_walls_union)
        if op:
            openings.append(op)

    # 2. INSERT block groups: extract dominant linear span (ignoring swing arcs)
    for _, items in by_insert.items():
        layer_name = items[0][0]
        ents = [e for _, e in items]
        op = _block_entities_to_opening(ents, layer_name, all_walls_union)
        if op:
            openings.append(op)

    return openings


def _is_door_swing_arc(arc_ent: Dict[str, Any], leaf_lines: List[Tuple[Tuple[float, float], Tuple[float, float]]]) -> bool:
    c = arc_ent.get("center", (0.0, 0.0))
    r = float(arc_ent.get("radius", 0.0))
    if r <= 1e-3:
        return True
    for p0, p1 in leaf_lines:
        seg_len = math.hypot(p1[0] - p0[0], p1[1] - p0[1])
        d0 = math.hypot(p0[0] - c[0], p0[1] - c[1])
        d1 = math.hypot(p1[0] - c[0], p1[1] - c[1])
        if min(d0, d1) < max(0.2, 0.25 * r) and abs(seg_len - r) < max(0.25, 0.3 * r):
            return True
    # Any quarter/half-circle arc on a door layer is almost always a 2D swing symbol
    sa = float(arc_ent.get("start_angle", 0.0))
    ea = float(arc_ent.get("end_angle", 90.0))
    sweep = (ea - sa) % 360.0
    if 30.0 <= sweep <= 185.0 and len(leaf_lines) > 0:
        return True
    return False


def _block_entities_to_opening(
    ents: List[Dict[str, Any]],
    layer_name: str,
    all_walls_union: Any,
) -> Optional[Dict[str, Any]]:
    # Collect all non-arc linear endpoints from the block
    pts: List[Tuple[float, float]] = []
    for ent in ents:
        if ent.get("type") in ("LINE", "POLYLINE"):
            pts.extend(ent.get("points", []))
    if len(pts) < 2:
        for ent in ents:
            if ent.get("type") == "ARC":
                c = ent.get("center", (0.0, 0.0))
                r = float(ent.get("radius", 0.9))
                sa = math.radians(float(ent.get("start_angle", 0.0)))
                return _segment_to_opening(c, (c[0] + r * math.cos(sa), c[1] + r * math.sin(sa)), layer_name, all_walls_union)
        return None

    # Find farthest pair of points as major opening span
    arr = np.array(pts, dtype=float)
    min_x, min_y = arr.min(axis=0)
    max_x, max_y = arr.max(axis=0)
    dx = max_x - min_x
    dy = max_y - min_y
    if dx >= dy:
        p0 = (float(min_x), float((min_y + max_y) / 2.0))
        p1 = (float(max_x), float((min_y + max_y) / 2.0))
    else:
        p0 = (float((min_x + max_x) / 2.0), float(min_y))
        p1 = (float((min_x + max_x) / 2.0), float(max_y))
    return _segment_to_opening(p0, p1, layer_name, all_walls_union)


def _entity_to_opening(
    ent: Dict[str, Any],
    layer_name: str,
    all_walls_union: Any,
) -> Optional[Dict[str, Any]]:
    etype = ent.get("type")
    if etype == "LINE":
        pts = ent.get("points", [])
        if len(pts) == 2:
            return _segment_to_opening(pts[0], pts[1], layer_name, all_walls_union)
    elif etype == "POLYLINE":
        pts = ent.get("points", [])
        is_closed = bool(ent.get("is_closed", False))
        if is_closed and len(pts) >= 3:
            poly = _entity_to_2d_polygon(ent, default_thickness=0.0)
            if poly and not poly.is_empty:
                mrr = poly.minimum_rotated_rectangle
                coords = list(mrr.exterior.coords)[:-1]
                if len(coords) == 4:
                    e1 = math.hypot(coords[1][0] - coords[0][0], coords[1][1] - coords[0][1])
                    e2 = math.hypot(coords[2][0] - coords[1][0], coords[2][1] - coords[1][1])
                    if e1 >= e2:
                        p0 = ((coords[0][0] + coords[3][0]) / 2.0, (coords[0][1] + coords[3][1]) / 2.0)
                        p1 = ((coords[1][0] + coords[2][0]) / 2.0, (coords[1][1] + coords[2][1]) / 2.0)
                    else:
                        p0 = ((coords[0][0] + coords[1][0]) / 2.0, (coords[0][1] + coords[1][1]) / 2.0)
                        p1 = ((coords[3][0] + coords[2][0]) / 2.0, (coords[3][1] + coords[2][1]) / 2.0)
                    return _segment_to_opening(p0, p1, layer_name, all_walls_union)
        if len(pts) >= 2:
            return _segment_to_opening(pts[0], pts[-1], layer_name, all_walls_union)
    return None


def _segment_to_opening(
    p0: Tuple[float, float],
    p1: Tuple[float, float],
    layer_name: str,
    all_walls_union: Any,
) -> Optional[Dict[str, Any]]:
    dx = p1[0] - p0[0]
    dy = p1[1] - p0[1]
    length = math.hypot(dx, dy)
    if length < 0.05:
        return None

    ux, uy = dx / length, dy / length
    nx, ny = -uy, ux

    # Build a ±0.35m probe box across the wall so openings drawn on inner/outer/center wall lines
    # punch cleanly through the entire wall thickness.
    probe_half = 0.35
    cutter_coords = [
        (p0[0] - nx * probe_half, p0[1] - ny * probe_half),
        (p1[0] - nx * probe_half, p1[1] - ny * probe_half),
        (p1[0] + nx * probe_half, p1[1] + ny * probe_half),
        (p0[0] + nx * probe_half, p0[1] + ny * probe_half),
    ]
    probe_poly = Polygon(cutter_coords)

    # Snap frame/panel footprint to the actual intersecting wall thickness if a wall is present
    u_min, u_max = 0.0, length
    n_min, n_max = -DEFAULT_WALL_THICKNESS / 2.0, DEFAULT_WALL_THICKNESS / 2.0
    cutter = probe_poly

    if all_walls_union is not None and not all_walls_union.is_empty and probe_poly.intersects(all_walls_union):
        # Probe wall thickness using interior sample rays (25%, 50%, 75%) so perpendicular
        # T-junction walls touching an endpoint do not distort the opening's wall thickness.
        ns_samples: List[Tuple[float, float]] = []
        for frac in (0.25, 0.50, 0.75):
            px = p0[0] + ux * (length * frac)
            py = p0[1] + uy * (length * frac)
            ray = LineString([
                (px - nx * probe_half, py - ny * probe_half),
                (px + nx * probe_half, py + ny * probe_half),
            ])
            ray_inter = ray.intersection(all_walls_union)
            if not ray_inter.is_empty:
                ray_coords = []
                if ray_inter.geom_type == "LineString":
                    ray_coords = list(ray_inter.coords)
                elif hasattr(ray_inter, "geoms"):
                    for g in ray_inter.geoms:
                        if g.geom_type == "LineString":
                            ray_coords.extend(list(g.coords))
                if ray_coords:
                    r_ns = [(cx - px) * nx + (cy - py) * ny for cx, cy in ray_coords]
                    span_min, span_max = min(r_ns), max(r_ns)
                    if 0.02 < (span_max - span_min) <= 0.65:
                        ns_samples.append((span_min, span_max))

        if ns_samples:
            # Choose the tightest consistent wall span (immune to single-ray corner anomalies)
            ns_samples.sort(key=lambda pair: pair[1] - pair[0])
            n_min_i, n_max_i = ns_samples[len(ns_samples) // 2]
            n_min, n_max = n_min_i, n_max_i
            pad_n = 0.02
            cutter = Polygon([
                (p0[0] + ux * u_min + nx * (n_min - pad_n), p0[1] + uy * u_min + ny * (n_min - pad_n)),
                (p0[0] + ux * u_max + nx * (n_min - pad_n), p0[1] + uy * u_max + ny * (n_min - pad_n)),
                (p0[0] + ux * u_max + nx * (n_max + pad_n), p0[1] + uy * u_max + ny * (n_max + pad_n)),
                (p0[0] + ux * u_min + nx * (n_max + pad_n), p0[1] + uy * u_min + ny * (n_max + pad_n)),
            ])

    return {
        "layer_name": layer_name,
        "origin": p0,
        "u": (ux, uy),
        "n": (nx, ny),
        "u_range": (u_min, u_max),
        "n_range": (n_min, n_max),
        "cutter": cutter,
    }


def _local_box_polygon(
    origin: Tuple[float, float],
    u: Tuple[float, float],
    n: Tuple[float, float],
    u0: float,
    u1: float,
    n0: float,
    n1: float,
) -> Polygon:
    ox, oy = origin
    ux, uy = u
    nx, ny = n
    return Polygon([
        (ox + ux * u0 + nx * n0, oy + uy * u0 + ny * n0),
        (ox + ux * u1 + nx * n0, oy + uy * u1 + ny * n0),
        (ox + ux * u1 + nx * n1, oy + uy * u1 + ny * n1),
        (ox + ux * u0 + nx * n1, oy + uy * u0 + ny * n1),
    ])


def _build_opening_frame_panel_mesh(
    op: Dict[str, Any],
    category: str,
    min_z: float,
    max_z: float,
) -> Optional[Dict[str, Any]]:
    """
    Constructs a clean non-overlapping 3D frame + panel mesh inside an opening.
    """
    origin = op["origin"]
    u = op["u"]
    n = op["n"]
    u0, u1 = op["u_range"]
    n0, n1 = op["n_range"]

    width = u1 - u0
    thickness = n1 - n0
    if width <= 0.05 or thickness <= 0.01:
        return None

    frame_w = min(0.05, width * 0.12)
    n_mid = (n0 + n1) * 0.5
    parts: List[Dict[str, Any]] = []

    def add_box(bu0: float, bu1: float, bn0: float, bn1: float, bz0: float, bz1: float):
        if bu1 - bu0 <= 1e-4 or bn1 - bn0 <= 1e-4 or bz1 - bz0 <= 1e-4:
            return
        poly = _local_box_polygon(origin, u, n, bu0, bu1, bn0, bn1)
        m = _extrude_polygon_to_3d(poly, bz0, bz1)
        if m:
            parts.append(m)

    if category == "door":
        # Left & right jambs, top header, and recessed central door panel
        add_box(u0, u0 + frame_w, n0, n1, min_z, max_z)
        add_box(u1 - frame_w, u1, n0, n1, min_z, max_z)
        add_box(u0 + frame_w, u1 - frame_w, n0, n1, max_z - frame_w, max_z)
        panel_half_t = min(0.025, thickness * 0.25)
        add_box(u0 + frame_w, u1 - frame_w, n_mid - panel_half_t, n_mid + panel_half_t, min_z + 0.01, max_z - frame_w)
    else:
        # Window: left/right jambs, sill bar, head bar, and centered glass pane
        add_box(u0, u0 + frame_w, n0, n1, min_z, max_z)
        add_box(u1 - frame_w, u1, n0, n1, min_z, max_z)
        add_box(u0 + frame_w, u1 - frame_w, n0, n1, min_z, min_z + frame_w)
        add_box(u0 + frame_w, u1 - frame_w, n0, n1, max_z - frame_w, max_z)
        pane_half_t = min(0.015, thickness * 0.18)
        add_box(u0 + frame_w, u1 - frame_w, n_mid - pane_half_t, n_mid + pane_half_t, min_z + frame_w, max_z - frame_w)

    return _merge_mesh_parts(parts)


def _iter_polygons(geom: Any) -> List[Polygon]:
    if geom is None or geom.is_empty:
        return []
    if isinstance(geom, Polygon):
        return [geom]
    if isinstance(geom, (MultiPolygon, GeometryCollection)):
        out: List[Polygon] = []
        for g in geom.geoms:
            out.extend(_iter_polygons(g))
        return out
    return []


def _extrude_any_geometry(geom: Any, min_z: float, max_z: float) -> List[Dict[str, Any]]:
    meshes: List[Dict[str, Any]] = []
    for p in _iter_polygons(geom):
        if p.area > 1e-5:
            m = _extrude_polygon_to_3d(p, min_z=min_z, max_z=max_z)
            if m:
                meshes.append(m)
    return meshes


def _merge_mesh_parts(parts: List[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    if not parts:
        return None
    if len(parts) == 1:
        return parts[0]

    vertices: List[List[float]] = []
    faces: List[List[int]] = []
    offset = 0
    for part in parts:
        p_verts = part["vertices"]
        p_faces = part["faces"]
        vertices.extend(p_verts)
        for f in p_faces:
            faces.append([f[0] + offset, f[1] + offset, f[2] + offset])
        offset += len(p_verts)

    if not vertices or not faces:
        return None

    v_arr = np.array(vertices)
    bbox = [
        float(v_arr[:, 0].min()), float(v_arr[:, 1].min()), float(v_arr[:, 2].min()),
        float(v_arr[:, 0].max()), float(v_arr[:, 1].max()), float(v_arr[:, 2].max()),
    ]
    return {"vertices": vertices, "faces": faces, "bbox": bbox}


def _compute_overall_3d_bbox(meshes: List[Dict[str, Any]], fallback_2d: Optional[List[float]]) -> List[float]:
    if meshes:
        xs_min = min(m["bbox"][0] for m in meshes if m.get("bbox"))
        ys_min = min(m["bbox"][1] for m in meshes if m.get("bbox"))
        zs_min = min(m["bbox"][2] for m in meshes if m.get("bbox"))
        xs_max = max(m["bbox"][3] for m in meshes if m.get("bbox"))
        ys_max = max(m["bbox"][4] for m in meshes if m.get("bbox"))
        zs_max = max(m["bbox"][5] for m in meshes if m.get("bbox"))
        return [round(xs_min, 3), round(ys_min, 3), round(zs_min, 3), round(xs_max, 3), round(ys_max, 3), round(zs_max, 3)]
    if fallback_2d and len(fallback_2d) >= 4:
        return [fallback_2d[0], fallback_2d[1], 0.0, fallback_2d[2], fallback_2d[3], DEFAULT_WALL_HEIGHT]
    return [-5.0, -4.0, 0.0, 5.0, 4.0, DEFAULT_WALL_HEIGHT]


def _entity_to_2d_polygon(entity: Dict[str, Any], default_thickness: float = DEFAULT_WALL_THICKNESS) -> Optional[Polygon]:
    """Converts a DXF entity dict into a Shapely 2D Polygon."""
    etype = entity.get("type")

    if etype == "LINE":
        pts = entity.get("points", [])
        if len(pts) == 2:
            ls = LineString(pts)
            if default_thickness > 0:
                return ls.buffer(default_thickness / 2.0, cap_style=2)

    elif etype == "POLYLINE":
        pts = entity.get("points", [])
        is_closed = entity.get("is_closed", False)

        if len(pts) >= 3 and is_closed:
            try:
                poly = Polygon(pts)
                if poly.is_valid and poly.area > 1e-5:
                    return poly
                elif not poly.is_valid:
                    poly = poly.buffer(0)
                    if isinstance(poly, Polygon) and poly.area > 1e-5:
                        return poly
            except Exception:
                pass

        if len(pts) >= 2:
            ls = LineString(pts)
            if default_thickness > 0:
                return ls.buffer(default_thickness / 2.0, cap_style=2)

    elif etype == "CIRCLE":
        c = entity.get("center", (0, 0))
        r = entity.get("radius", 0.5)
        return Point(c[0], c[1]).buffer(r)

    elif etype == "ARC":
        c = entity.get("center", (0, 0))
        r = entity.get("radius", 0.5)
        sa = entity.get("start_angle", 0)
        ea = entity.get("end_angle", 90)
        if ea < sa:
            ea += 360
        num_pts = max(8, int((ea - sa) / 10))
        angles = np.radians(np.linspace(sa, ea, num_pts))
        arc_pts = [(c[0] + r * math.cos(a), c[1] + r * math.sin(a)) for a in angles]
        if len(arc_pts) >= 2:
            ls = LineString(arc_pts)
            if default_thickness > 0:
                return ls.buffer(default_thickness / 2.0, cap_style=2)

    return None


def _extrude_polygon_to_3d(polygon: Polygon, min_z: float, max_z: float) -> Optional[Dict[str, Any]]:
    """
    Extrudes a 2D Shapely polygon (supporting concave shapes and interior holes)
    vertically between min_z and max_z, producing a closed 3D triangular mesh.
    """
    if polygon is None or polygon.is_empty:
        return None

    if not polygon.is_valid:
        polygon = polygon.buffer(0)
        if not isinstance(polygon, Polygon) or polygon.is_empty:
            return None

    poly = orient(polygon, sign=1.0)

    rings_coords: List[List[Tuple[float, float]]] = []
    ext_coords = [(float(x), float(y)) for x, y in poly.exterior.coords]
    if len(ext_coords) >= 2 and math.hypot(ext_coords[0][0] - ext_coords[-1][0], ext_coords[0][1] - ext_coords[-1][1]) < 1e-8:
        ext_coords = ext_coords[:-1]
    if len(ext_coords) < 3:
        return None
    rings_coords.append(ext_coords)

    for interior in poly.interiors:
        int_coords = [(float(x), float(y)) for x, y in interior.coords]
        if len(int_coords) >= 2 and math.hypot(int_coords[0][0] - int_coords[-1][0], int_coords[0][1] - int_coords[-1][1]) < 1e-8:
            int_coords = int_coords[:-1]
        if len(int_coords) >= 3:
            rings_coords.append(int_coords)

    pts_2d: List[Tuple[float, float]] = []
    ring_spans: List[Tuple[int, int]] = []
    for ring in rings_coords:
        start = len(pts_2d)
        pts_2d.extend(ring)
        ring_spans.append((start, len(ring)))

    num_verts = len(pts_2d)
    if num_verts < 3:
        return None

    vertices: List[List[float]] = []
    faces: List[List[int]] = []

    for x, y in pts_2d:
        vertices.append([float(x), float(y), float(min_z)])
    for x, y in pts_2d:
        vertices.append([float(x), float(y), float(max_z)])

    # Side wall faces for exterior (CCW) and all interior holes (CW)
    for start, count in ring_spans:
        for i in range(count):
            next_i = (i + 1) % count
            b1 = start + i
            b2 = start + next_i
            t1 = b1 + num_verts
            t2 = b2 + num_verts
            faces.append([b1, b2, t2])
            faces.append([b1, t2, t1])

    # Cap triangulation using Shapely constrained Delaunay (handles holes & concavities)
    coord_map: Dict[Tuple[float, float], int] = {}
    for idx, (x, y) in enumerate(pts_2d):
        coord_map[(round(x, 6), round(y, 6))] = idx

    def _find_idx(px: float, py: float) -> int:
        key = (round(px, 6), round(py, 6))
        if key in coord_map:
            return coord_map[key]
        best_idx = 0
        best_d = float('inf')
        for idx, (vx, vy) in enumerate(pts_2d):
            d = (vx - px) ** 2 + (vy - py) ** 2
            if d < best_d:
                best_d = d
                best_idx = idx
        return best_idx

    caps_added = False
    try:
        tris = shapely.constrained_delaunay_triangles(poly)
        for g in tris.geoms:
            tcoords = list(g.exterior.coords)[:-1]
            if len(tcoords) != 3:
                continue
            i0 = _find_idx(tcoords[0][0], tcoords[0][1])
            i1 = _find_idx(tcoords[1][0], tcoords[1][1])
            i2 = _find_idx(tcoords[2][0], tcoords[2][1])
            if len({i0, i1, i2}) < 3:
                continue
            p0, p1, p2 = pts_2d[i0], pts_2d[i1], pts_2d[i2]
            cross = (p1[0] - p0[0]) * (p2[1] - p0[1]) - (p1[1] - p0[1]) * (p2[0] - p0[0])
            if cross < 0:
                i1, i2 = i2, i1
            faces.append([i0, i2, i1])
            faces.append([num_verts + i0, num_verts + i1, num_verts + i2])
            caps_added = True
    except Exception as e:
        logger.warning(f"Constrained Delaunay triangulation fallback: {e}")

    if not caps_added and len(ring_spans) == 1:
        for i in range(1, num_verts - 1):
            faces.append([0, i + 1, i])
            faces.append([num_verts, num_verts + i, num_verts + i + 1])

    v_arr = np.array(vertices)
    bbox = [
        float(v_arr[:, 0].min()), float(v_arr[:, 1].min()), float(v_arr[:, 2].min()),
        float(v_arr[:, 0].max()), float(v_arr[:, 1].max()), float(v_arr[:, 2].max()),
    ]

    return {
        "vertices": vertices,
        "faces": faces,
        "bbox": bbox,
    }


def _dxf_color_to_hex(color_idx: int) -> str:
    """Maps AutoCAD ACI colors (1-7) to non-black hex color strings."""
    aci_map = {
        1: "#d97757",  # Wall terracotta
        2: "#eab308",  # Interior yellow
        3: "#8b4513",  # Door brown
        4: "#7dd3fc",  # Window light-blue
        5: "#94a3b8",  # Floor slate
        6: "#c084fc",  # Magenta
        7: "#cbd5e1",  # Light gray
    }
    return aci_map.get(color_idx, "#9ca3af")
