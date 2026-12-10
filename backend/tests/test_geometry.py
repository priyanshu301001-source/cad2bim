import pytest
from app.geometry import build_3d_geometry, _extrude_polygon_to_3d
from shapely.geometry import Polygon

def test_extrude_polygon_to_3d():
    poly = Polygon([(0, 0), (5, 0), (5, 5), (0, 5)])
    mesh = _extrude_polygon_to_3d(poly, min_z=0.0, max_z=3.0)
    assert mesh is not None
    assert len(mesh["vertices"]) == 8 # 4 bottom + 4 top
    assert len(mesh["faces"]) >= 6   # triangulated sides + caps
    assert mesh["bbox"] == [0.0, 0.0, 0.0, 5.0, 5.0, 3.0]

def test_build_3d_geometry_pipeline():
    parsed_dxf = {
        "bbox": [0, 0, 10, 8],
        "layers": {
            "WALLS": {
                "color": 1,
                "entities": [
                    {
                        "type": "POLYLINE",
                        "points": [(0, 0), (10, 0), (10, 8), (0, 8)],
                        "is_closed": True
                    }
                ]
            }
        }
    }
    layer_mappings = [
        {"layer_name": "WALLS", "category": "wall", "subtype": "exterior", "inferred_height": 3.0}
    ]

    geom = build_3d_geometry(parsed_dxf, layer_mappings)
    assert "meshes" in geom
    assert len(geom["meshes"]) >= 1
    wall_mesh = geom["meshes"][0]
    assert wall_mesh["group"] == "Walls"
    assert wall_mesh["height"] == 3.0


def test_wall_openings_for_doors_and_windows():
    parsed_dxf = {
        "bbox": [-5.0, -0.2, 5.0, 0.2],
        "layers": {
            "A-WALL": {
                "color": 1,
                "entities": [
                    {"type": "LINE", "points": [(-5.0, 0.0), (5.0, 0.0)]}
                ],
            },
            "A-DOOR": {
                "color": 3,
                "entities": [
                    {"type": "LINE", "points": [(-3.0, 0.0), (-2.1, 0.0)]},
                    {"type": "ARC", "center": (-3.0, 0.0), "radius": 0.9, "start_angle": 0, "end_angle": 90},
                ],
            },
            "A-WIND": {
                "color": 4,
                "entities": [
                    {"type": "LINE", "points": [(1.0, 0.0), (3.0, 0.0)]},
                ],
            },
        },
    }
    mappings = [
        {"layer_name": "A-WALL", "category": "wall", "subtype": "exterior", "inferred_height": 2.8},
        {"layer_name": "A-DOOR", "category": "door", "subtype": "swing", "inferred_height": 2.1},
        {"layer_name": "A-WIND", "category": "window", "subtype": "glass", "inferred_height": 1.2},
    ]

    geom = build_3d_geometry(parsed_dxf, mappings)
    assert geom["total_vertices"] > 0
    assert len(geom["grouped_meshes"]["walls"]) == 1
    assert len(geom["grouped_meshes"]["doors"]) == 1
    assert len(geom["grouped_meshes"]["windows"]) == 1

    door = geom["grouped_meshes"]["doors"][0]
    assert door["color"] == "#8b4513"
    assert door["bbox"][2] == 0.0 and abs(door["bbox"][5] - 2.1) < 1e-4

    window = geom["grouped_meshes"]["windows"][0]
    assert window["color"] == "#7dd3fc"
    assert window["transparent"] is True
    assert abs(window["bbox"][2] - 0.9) < 1e-4 and abs(window["bbox"][5] - 2.1) < 1e-4

    # Confirm wall has vertices at sill (0.9m) and head (2.1m) due to opening cuts
    wall_zs = {round(v[2], 2) for v in geom["grouped_meshes"]["walls"][0]["vertices"]}
    assert {0.0, 0.9, 2.1, 2.8}.issubset(wall_zs)
