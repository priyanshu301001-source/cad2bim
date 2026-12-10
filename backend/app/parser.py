import io
import math
import os
import logging
from typing import Dict, List, Any, Optional, Iterable
import ezdxf
from ezdxf.document import Drawing

logger = logging.getLogger("cad2bim.parser")

UNIT_CODES = {
    0: "unitless",
    1: "in",
    2: "ft",
    3: "mi",
    4: "mm",
    5: "cm",
    6: "m",
    7: "km",
    10: "yd",
    14: "dm",
}

UNIT_SCALE_TO_METERS = {
    1: 0.0254,
    2: 0.3048,
    3: 1609.344,
    4: 0.001,
    5: 0.01,
    6: 1.0,
    7: 1000.0,
    10: 0.9144,
    14: 0.1,
}


class DXFParseException(Exception):
    def __init__(self, code: str, message: str):
        self.code = code
        self.message = message
        super().__init__(message)


def _read_dxf_doc(file_bytes: bytes) -> Drawing:
    """Safely decodes and parses binary DXFs, text DXFs, and zipped DXFs."""
    # 1. Zip DXF
    if file_bytes.startswith(b'PK'):
        try:
            return ezdxf.readzip(io.BytesIO(file_bytes))
        except Exception as e:
            logger.warning(f"Failed to read zipped DXF: {e}")

    # 2. Binary DXF
    if b'\x00' in file_bytes[:128] or b'AutoCAD Binary DXF' in file_bytes[:128]:
        try:
            return ezdxf.read(io.BytesIO(file_bytes))
        except Exception as e:
            logger.warning(f"Failed to read binary DXF: {e}")

    # 3. UTF-8 Text DXF
    try:
        text = file_bytes.decode('utf-8', errors='strict').replace('\r\n', '\n')
        return ezdxf.read(io.StringIO(text))
    except (UnicodeDecodeError, Exception):
        pass

    # 4. Latin1 Text DXF
    try:
        text = file_bytes.decode('latin1', errors='ignore').replace('\r\n', '\n')
        return ezdxf.read(io.StringIO(text))
    except Exception:
        pass

    # 5. Final fallback
    try:
        return ezdxf.read(io.BytesIO(file_bytes))
    except Exception as e:
        raise DXFParseException("CORRUPT_DXF", f"Failed to parse DXF file format: {str(e)}")


def _iter_expanded_entities(
    entities: Iterable[Any],
    parent_layer: Optional[str] = None,
    block_name: Optional[str] = None,
    insert_id: Optional[str] = None,
    depth: int = 0,
    counter: Optional[List[int]] = None,
):
    """Yields (entity, effective_layer, block_name, insert_id), expanding INSERT blocks recursively."""
    if counter is None:
        counter = [0]

    for entity in entities:
        dxftype = entity.dxftype()
        raw_layer = getattr(entity.dxf, 'layer', None) or "0"
        effective_layer = parent_layer if (parent_layer and parent_layer != "0" and raw_layer == "0") else raw_layer

        if dxftype == 'INSERT' and depth < 5:
            ins_block_name = getattr(entity.dxf, 'name', None) or block_name
            counter[0] += 1
            cur_insert_id = insert_id or f"ins_{counter[0]}_{ins_block_name or 'blk'}"
            try:
                virtual = list(entity.virtual_entities())
                yield from _iter_expanded_entities(
                    virtual,
                    parent_layer=effective_layer,
                    block_name=ins_block_name,
                    insert_id=cur_insert_id,
                    depth=depth + 1,
                    counter=counter,
                )
            except Exception as e:
                logger.warning(f"Failed expanding INSERT block '{ins_block_name}': {e}")
        else:
            yield entity, effective_layer, block_name, insert_id


def parse_dxf_stream(file_bytes: bytes, filename: str = "upload.dxf") -> Dict[str, Any]:
    """
    Parses DXF stream bytes, validates file type & structure, extracts geometry by layer/block,
    normalizes units to meters, and returns a structured payload + compact summary JSON.
    """
    ext = os.path.splitext((filename or "").strip())[1].lower()
    if ext == ".dxg":
        raise DXFParseException("UNSUPPORTED_DXG", "Export as DXF from AutoCAD/LibreCAD first")
    if ext and ext != ".dxf":
        raise DXFParseException(
            "UNSUPPORTED_FILE_TYPE",
            "Only .dxf files are supported. Export as DXF from AutoCAD/LibreCAD first.",
        )

    if not file_bytes or len(file_bytes) == 0:
        raise DXFParseException("EMPTY_FILE", "The uploaded DXF file is empty (0 bytes).")

    doc = _read_dxf_doc(file_bytes)

    try:
        msp = doc.modelspace()
    except Exception as e:
        raise DXFParseException("NO_MODELSPACE", f"DXF document missing valid modelspace: {str(e)}")

    units_code = int(doc.header.get('$INSUNITS', 0) or 0)
    units_str = UNIT_CODES.get(units_code, "unitless")

    raw_min_x, raw_min_y = float('inf'), float('inf')
    raw_max_x, raw_max_y = float('-inf'), float('-inf')

    layer_table = {}
    for layer in doc.layers:
        layer_table[layer.dxf.name] = {
            "name": layer.dxf.name,
            "color": layer.dxf.color,
            "is_off": layer.is_off(),
            "is_frozen": layer.is_frozen(),
        }

    raw_extracted_layers: Dict[str, Dict[str, Any]] = {}
    total_entities = 0
    all_blocks: set[str] = set()

    for entity, layer_name, block_name, insert_id in _iter_expanded_entities(msp):
        total_entities += 1
        dxftype = entity.dxftype()

        if layer_name not in raw_extracted_layers:
            raw_extracted_layers[layer_name] = {
                "layer_name": layer_name,
                "color": layer_table.get(layer_name, {}).get("color", 7),
                "entities": [],
                "entity_counts": {},
                "block_names": set(),
                "closed_polylines_count": 0,
                "open_polylines_count": 0,
                "bbox": [float('inf'), float('inf'), float('-inf'), float('-inf')],
            }

        layer_data = raw_extracted_layers[layer_name]
        layer_data["entity_counts"][dxftype] = layer_data["entity_counts"].get(dxftype, 0) + 1
        if block_name:
            layer_data["block_names"].add(block_name)
            all_blocks.add(block_name)

        parsed_entity: Optional[Dict[str, Any]] = None

        if dxftype == 'LINE':
            start = (float(entity.dxf.start.x), float(entity.dxf.start.y))
            end = (float(entity.dxf.end.x), float(entity.dxf.end.y))
            parsed_entity = {"type": "LINE", "points": [start, end]}
            _update_bbox(layer_data["bbox"], start[0], start[1])
            _update_bbox(layer_data["bbox"], end[0], end[1])
            raw_min_x, raw_min_y = min(raw_min_x, start[0], end[0]), min(raw_min_y, start[1], end[1])
            raw_max_x, raw_max_y = max(raw_max_x, start[0], end[0]), max(raw_max_y, start[1], end[1])

        elif dxftype in ('LWPOLYLINE', 'POLYLINE'):
            pts = []
            try:
                if dxftype == 'LWPOLYLINE':
                    pts = [(float(p[0]), float(p[1])) for p in entity.get_points('xy')]
                else:
                    pts = [(float(v.dxf.location.x), float(v.dxf.location.y)) for v in entity.vertices]
            except Exception as e:
                logger.warning(f"Error parsing polyline points: {e}")

            if pts:
                is_closed = bool(entity.closed)
                if not is_closed and len(pts) > 2:
                    d = math.hypot(pts[0][0] - pts[-1][0], pts[0][1] - pts[-1][1])
                    if d < 1e-4:
                        is_closed = True

                if is_closed:
                    layer_data["closed_polylines_count"] += 1
                else:
                    layer_data["open_polylines_count"] += 1

                parsed_entity = {"type": "POLYLINE", "points": pts, "is_closed": is_closed}
                for px, py in pts:
                    _update_bbox(layer_data["bbox"], px, py)
                    raw_min_x, raw_min_y = min(raw_min_x, px), min(raw_min_y, py)
                    raw_max_x, raw_max_y = max(raw_max_x, px), max(raw_max_y, py)

        elif dxftype in ('SPLINE', 'ELLIPSE'):
            try:
                from ezdxf import path as ez_path
                p = ez_path.make_path(entity)
                pts = [(float(v.x), float(v.y)) for v in p.flattening(0.05)]
                if len(pts) >= 2:
                    is_closed = math.hypot(pts[0][0] - pts[-1][0], pts[0][1] - pts[-1][1]) < 1e-3 and len(pts) > 2
                    if is_closed:
                        layer_data["closed_polylines_count"] += 1
                    else:
                        layer_data["open_polylines_count"] += 1
                    parsed_entity = {"type": "POLYLINE", "points": pts, "is_closed": is_closed}
                    for px, py in pts:
                        _update_bbox(layer_data["bbox"], px, py)
                        raw_min_x, raw_min_y = min(raw_min_x, px), min(raw_min_y, py)
                        raw_max_x, raw_max_y = max(raw_max_x, px), max(raw_max_y, py)
            except Exception as e:
                logger.warning(f"Error flattening {dxftype}: {e}")

        elif dxftype == 'CIRCLE':
            center = (float(entity.dxf.center.x), float(entity.dxf.center.y))
            radius = float(entity.dxf.radius)
            parsed_entity = {"type": "CIRCLE", "center": center, "radius": radius}
            _update_bbox(layer_data["bbox"], center[0] - radius, center[1] - radius)
            _update_bbox(layer_data["bbox"], center[0] + radius, center[1] + radius)
            raw_min_x, raw_min_y = min(raw_min_x, center[0] - radius), min(raw_min_y, center[1] - radius)
            raw_max_x, raw_max_y = max(raw_max_x, center[0] + radius), max(raw_max_y, center[1] + radius)

        elif dxftype == 'ARC':
            center = (float(entity.dxf.center.x), float(entity.dxf.center.y))
            radius = float(entity.dxf.radius)
            start_angle = float(entity.dxf.start_angle)
            end_angle = float(entity.dxf.end_angle)
            parsed_entity = {
                "type": "ARC",
                "center": center,
                "radius": radius,
                "start_angle": start_angle,
                "end_angle": end_angle,
            }
            _update_bbox(layer_data["bbox"], center[0] - radius, center[1] - radius)
            _update_bbox(layer_data["bbox"], center[0] + radius, center[1] + radius)
            raw_min_x, raw_min_y = min(raw_min_x, center[0] - radius), min(raw_min_y, center[1] - radius)
            raw_max_x, raw_max_y = max(raw_max_x, center[0] + radius), max(raw_max_y, center[1] + radius)

        elif dxftype in ('TEXT', 'MTEXT'):
            text_str = entity.dxf.text if hasattr(entity.dxf, 'text') else getattr(entity, 'text', '')
            parsed_entity = {"type": "TEXT", "text": text_str}

        if parsed_entity:
            if block_name:
                parsed_entity["block_name"] = block_name
            if insert_id:
                parsed_entity["insert_id"] = insert_id
            layer_data["entities"].append(parsed_entity)

    if total_entities == 0 or not raw_extracted_layers:
        raise DXFParseException("EMPTY_DXF", "DXF contains no extractable 2D geometry entities in modelspace.")

    # Calculate scale factor to normalize units to meters
    raw_width = raw_max_x - raw_min_x if raw_max_x > raw_min_x else 10.0
    raw_height = raw_max_y - raw_min_y if raw_max_y > raw_min_y else 10.0

    if units_code in UNIT_SCALE_TO_METERS:
        scale_factor = UNIT_SCALE_TO_METERS[units_code]
    else:
        # Unitless ($INSUNITS == 0): infer mm or cm from drawing extent
        scale_factor = 1.0
        if raw_width > 500 or raw_height > 500:
            scale_factor = 0.001
            units_str = "mm (inferred)"
        elif raw_width > 50 or raw_height > 50:
            scale_factor = 0.01
            units_str = "cm (inferred)"
        else:
            units_str = "m (inferred)"

    # Center shift: shift drawing center to (0, 0)
    cx = (raw_min_x + raw_max_x) / 2.0 if raw_min_x != float('inf') else 0.0
    cy = (raw_min_y + raw_max_y) / 2.0 if raw_min_y != float('inf') else 0.0

    min_x, min_y = float('inf'), float('inf')
    max_x, max_y = float('-inf'), float('-inf')

    extracted_layers: Dict[str, Dict[str, Any]] = {}

    for l_name, l_data in raw_extracted_layers.items():
        scaled_entities = []
        l_min_x, l_min_y = float('inf'), float('inf')
        l_max_x, l_max_y = float('-inf'), float('-inf')

        for ent in l_data["entities"]:
            scaled_ent = dict(ent)
            etype = ent.get("type")
            if etype in ("LINE", "POLYLINE"):
                pts = ent.get("points", [])
                scaled_pts = [((px - cx) * scale_factor, (py - cy) * scale_factor) for px, py in pts]
                scaled_ent["points"] = scaled_pts
                for sx, sy in scaled_pts:
                    l_min_x, l_min_y = min(l_min_x, sx), min(l_min_y, sy)
                    l_max_x, l_max_y = max(l_max_x, sx), max(l_max_y, sy)
                    min_x, min_y = min(min_x, sx), min(min_y, sy)
                    max_x, max_y = max(max_x, sx), max(max_y, sy)
            elif etype in ("CIRCLE", "ARC"):
                c = ent.get("center", (0, 0))
                r = ent.get("radius", 1.0) * scale_factor
                sc = ((c[0] - cx) * scale_factor, (c[1] - cy) * scale_factor)
                scaled_ent["center"] = sc
                scaled_ent["radius"] = r
                l_min_x, l_min_y = min(l_min_x, sc[0] - r), min(l_min_y, sc[1] - r)
                l_max_x, l_max_y = max(l_max_x, sc[0] + r), max(l_max_y, sc[1] + r)
                min_x, min_y = min(min_x, sc[0] - r), min(min_y, sc[1] - r)
                max_x, max_y = max(max_x, sc[0] + r), max(max_y, sc[1] + r)

            scaled_entities.append(scaled_ent)

        l_bbox = [
            0.0 if l_min_x == float('inf') else round(l_min_x, 3),
            0.0 if l_min_y == float('inf') else round(l_min_y, 3),
            0.0 if l_max_x == float('-inf') else round(l_max_x, 3),
            0.0 if l_max_y == float('-inf') else round(l_max_y, 3),
        ]

        extracted_layers[l_name] = {
            "layer_name": l_name,
            "color": l_data["color"],
            "entities": scaled_entities,
            "entity_counts": l_data["entity_counts"],
            "block_names": sorted(l_data["block_names"]),
            "closed_polylines_count": l_data["closed_polylines_count"],
            "open_polylines_count": l_data["open_polylines_count"],
            "bbox": l_bbox,
        }

    if min_x == float('inf'):
        min_x, min_y, max_x, max_y = -5.0, -4.0, 5.0, 4.0

    compact_summary = {
        "filename": filename,
        "units": "m",
        "source_units": units_str,
        "scale_to_meters": scale_factor,
        "overall_bbox": [round(min_x, 3), round(min_y, 3), round(max_x, 3), round(max_y, 3)],
        "width": round(max_x - min_x, 3),
        "height": round(max_y - min_y, 3),
        "total_entities": total_entities,
        "blocks": sorted(all_blocks),
        "layers": [],
    }

    for l_name, l_data in extracted_layers.items():
        bbox = l_data["bbox"]
        if math.isinf(bbox[0]):
            l_data["bbox"] = [0.0, 0.0, 0.0, 0.0]
        else:
            l_data["bbox"] = [round(bbox[0], 2), round(bbox[1], 2), round(bbox[2], 2), round(bbox[3], 2)]

        compact_summary["layers"].append({
            "layer_name": l_name,
            "total_count": len(l_data["entities"]),
            "entity_counts": l_data["entity_counts"],
            "block_names": l_data["block_names"],
            "closed_polylines": l_data["closed_polylines_count"],
            "open_polylines": l_data["open_polylines_count"],
            "bbox": l_data["bbox"],
            "bbox_width": round(l_data["bbox"][2] - l_data["bbox"][0], 2),
            "bbox_height": round(l_data["bbox"][3] - l_data["bbox"][1], 2),
        })

    return {
        "summary": compact_summary,
        "layers": extracted_layers,
        "units": "m",
        "source_units": units_str,
        "bbox": [min_x, min_y, max_x, max_y],
    }


def _update_bbox(bbox: List[float], x: float, y: float):
    bbox[0] = min(bbox[0], x)
    bbox[1] = min(bbox[1], y)
    bbox[2] = max(bbox[2], x)
    bbox[3] = max(bbox[3], y)
