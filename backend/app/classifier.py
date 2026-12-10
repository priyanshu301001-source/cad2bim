import json
import os
import re
import logging
from typing import Dict, List, Any, Optional, Tuple

logger = logging.getLogger("cad2bim.classifier")

KEYWORDS_WALL = ["wall", "paroi", "wand", "mur", "partition", "masonry", "a-wall", "arch-wall", "struct"]
KEYWORDS_DOOR = ["door", "porte", "tuer", "a-door", "arch-door", "opening", "entry", "gate"]
KEYWORDS_WINDOW = ["wind", "wnd", "glaz", "fenetre", "fen", "glass", "a-glaz", "arch-glaz", "casement", "sash"]
KEYWORDS_ROOM = ["room", "floor", "slab", "dalle", "pièce", "espace", "area", "zone", "a-flor", "flor", "space"]
KEYWORDS_FURNITURE = ["furn", "meuble", "mbl", "desk", "chair", "table", "bed", "equip", "a-furn", "sofa", "sink"]
KEYWORDS_ANNO = ["anno", "text", "dim", "cotation", "title", "grid", "nappe", "legend", "defpoints", "note", "label"]

WORD_BOUNDARY_DOOR = re.compile(r"(?:^|[^a-z])(dr|dor)(?:[^a-z]|$)")
WORD_BOUNDARY_WINDOW = re.compile(r"(?:^|[^a-z])(win)(?:[^a-z]|$)")
WORD_BOUNDARY_EXT = re.compile(r"(?:^|[^a-z])(ext|extr|outer|exterior)(?:[^a-z]|$)")
WORD_BOUNDARY_INT = re.compile(r"(?:^|[^a-z])(int|intr|inner|interior|part|partition)(?:[^a-z]|$)")


def _match_name_category(raw_name: str) -> Optional[Tuple[str, str, float, float]]:
    """
    Matches a layer or block name against architectural rules.
    Returns (category, subtype, confidence, inferred_height) or None if ambiguous.
    """
    name = (raw_name or "").strip().lower()
    if not name:
        return None

    if any(k in name for k in KEYWORDS_ANNO):
        return ("annotation", "text", 0.95, 0.0)
    if any(k in name for k in KEYWORDS_DOOR) or WORD_BOUNDARY_DOOR.search(name):
        return ("door", "swing", 0.90, 2.1)
    if any(k in name for k in KEYWORDS_WINDOW) or WORD_BOUNDARY_WINDOW.search(name):
        return ("window", "glass", 0.90, 1.2)
    if any(k in name for k in KEYWORDS_WALL):
        if WORD_BOUNDARY_EXT.search(name) or "ext" in name or "outer" in name:
            return ("wall", "exterior", 0.92, 3.0)
        if WORD_BOUNDARY_INT.search(name) or "int" in name or "part" in name:
            return ("wall", "interior", 0.90, 2.8)
        return ("wall", "exterior", 0.88, 2.8)
    if any(k in name for k in KEYWORDS_ROOM):
        return ("room-boundary", "none", 0.88, 0.15)
    if any(k in name for k in KEYWORDS_FURNITURE):
        return ("furniture", "none", 0.82, 0.75)
    return None


def classify_block_name(block_name: Optional[str]) -> Optional[str]:
    """Classifies an INSERT block name into a category if it matches a deterministic rule."""
    if not block_name:
        return None
    matched = _match_name_category(block_name)
    return matched[0] if matched else None


def rule_based_classify(layer_summary: Dict[str, Any]) -> Dict[str, Any]:
    """
    Rules-first classifier based on layer names, block names, and geometric heuristics.
    Marks unmatched layers as ambiguous (confidence < 0.7) so Gemini only inspects those.
    """
    layer_name = layer_summary.get("layer_name", "") or ""
    block_names = layer_summary.get("block_names", []) or []
    closed_polys = layer_summary.get("closed_polylines", 0)
    open_polys = layer_summary.get("open_polylines", 0)
    total_count = layer_summary.get("total_count", 0)

    # 1. Layer name rules
    matched = _match_name_category(layer_name)
    if matched:
        category, subtype, confidence, inferred_height = matched
        return {
            "layer_name": layer_name,
            "category": category,
            "subtype": subtype,
            "confidence": confidence,
            "inferred_height": inferred_height,
            "method": "rule_based",
            "ambiguous": False,
        }

    # 2. Block name rules (when entities are placed on generic layers like '0')
    block_matches = [_match_name_category(b) for b in block_names]
    block_matches = [m for m in block_matches if m is not None]
    if block_matches:
        unique_cats = {m[0] for m in block_matches}
        if len(unique_cats) == 1:
            category, subtype, _, inferred_height = block_matches[0]
            return {
                "layer_name": layer_name,
                "category": category,
                "subtype": subtype,
                "confidence": 0.85,
                "inferred_height": inferred_height,
                "method": "rule_based_block",
                "ambiguous": False,
            }

    # 3. Ambiguous layer: provide geometric heuristic fallback + flag for Gemini
    if closed_polys > 0 and closed_polys / (total_count + 1e-5) > 0.6:
        category, subtype, inferred_height, confidence = "wall", "exterior", 2.8, 0.50
    elif open_polys > 0 and open_polys / (total_count + 1e-5) > 0.7:
        category, subtype, inferred_height, confidence = "wall", "interior", 2.8, 0.45
    else:
        category, subtype, inferred_height, confidence = "other", "none", 0.0, 0.30

    return {
        "layer_name": layer_name,
        "category": category,
        "subtype": subtype,
        "confidence": confidence,
        "inferred_height": inferred_height,
        "method": "rule_based_ambiguous",
        "ambiguous": True,
    }


def classify_layers_with_gemini(compact_summary: Dict[str, Any]) -> List[Dict[str, Any]]:
    """
    Classifies DXF layers/blocks using rules first, and queries Gemini API
    ONLY for ambiguous layers that did not match deterministic rules.
    """
    layers = compact_summary.get("layers", [])
    rule_results = [rule_based_classify(layer) for layer in layers]

    ambiguous_indices = [i for i, res in enumerate(rule_results) if res.get("ambiguous")]

    if not ambiguous_indices:
        logger.info(f"All {len(rule_results)} layers classified deterministically by rules; skipping Gemini.")
        return [_strip_internal(r) for r in rule_results]

    api_key = os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY")
    if not api_key:
        logger.info(
            f"{len(ambiguous_indices)} ambiguous layer(s) found, but no GEMINI_API_KEY is set. "
            "Using rule-based heuristic fallback."
        )
        return [_strip_internal(r) for r in rule_results]

    ambiguous_layers_payload = [layers[i] for i in ambiguous_indices]

    try:
        from google import genai
        client = genai.Client(api_key=api_key)

        gemini_input = {
            "filename": compact_summary.get("filename"),
            "units": compact_summary.get("units", "m"),
            "overall_bbox": compact_summary.get("overall_bbox"),
            "ambiguous_layers": ambiguous_layers_payload,
        }

        prompt = f"""You are an expert AutoCAD architectural AI assistant.
Classify ONLY these ambiguous 2D DXF layers into architectural categories based on their layer names, block_names, entity counts, and bounding boxes.

Ambiguous Layers Summary:
{json.dumps(gemini_input, indent=2)}

Return a strict JSON list of objects, one for each layer in ambiguous_layers:
[
  {{
    "layer_name": "<exact layer name>",
    "category": "wall" | "door" | "window" | "room-boundary" | "furniture" | "annotation" | "other",
    "subtype": "exterior" | "interior" | "swing" | "opening" | "glass" | "text" | "none",
    "confidence": 0.0 to 1.0,
    "inferred_height": height in meters (e.g. 2.8 for walls, 2.1 for doors, 1.2 for windows, 0.15 for floors/rooms)
  }}
]
Do not include any explanation or markdown wrapping outside the JSON list.
"""

        response = client.models.generate_content(
            model="gemini-2.5-flash",
            contents=prompt,
        )

        response_text = (response.text or "").strip()
        if "```" in response_text:
            match = re.search(r'```(?:json)?\s*(\[.*?\])\s*```', response_text, re.DOTALL)
            if match:
                response_text = match.group(1)

        parsed = json.loads(response_text)
        if isinstance(parsed, list):
            by_name = {}
            for item in parsed:
                lname = item.get("layer_name")
                if not lname:
                    continue
                cat = item.get("category", "other")
                if "inferred_height" not in item:
                    item["inferred_height"] = (
                        2.8 if cat == "wall" else
                        2.1 if cat == "door" else
                        1.2 if cat == "window" else
                        0.15 if cat == "room-boundary" else 0.0
                    )
                item["method"] = "gemini_ai"
                by_name[lname] = item

            for idx in ambiguous_indices:
                lname = rule_results[idx]["layer_name"]
                if lname in by_name:
                    rule_results[idx] = by_name[lname]

            logger.info(
                f"Classified {len(ambiguous_indices)} ambiguous layer(s) via Gemini; "
                f"{len(rule_results) - len(ambiguous_indices)} via rules."
            )

    except Exception as e:
        logger.warning(f"Gemini API classification failed for ambiguous layers: {e}. Keeping rule-based fallback.")

    return [_strip_internal(r) for r in rule_results]


def _strip_internal(item: Dict[str, Any]) -> Dict[str, Any]:
    cleaned = dict(item)
    cleaned.pop("ambiguous", None)
    return cleaned
