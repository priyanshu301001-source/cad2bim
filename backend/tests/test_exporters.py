import pytest
from app.exporters import generate_collada_dae, generate_kmz_bytes, export_skp_with_fallback

@pytest.fixture
def dummy_geometry():
    return {
        "meshes": [
            {
                "id": "mesh_1",
                "name": "Wall_1",
                "group": "Walls",
                "color": "#ff0000",
                "vertices": [[0,0,0], [1,0,0], [1,1,0], [0,1,0], [0,0,3], [1,0,3], [1,1,3], [0,1,3]],
                "faces": [[0,1,5], [0,5,4]]
            }
        ],
        "groups": {"Walls": ["mesh_1"], "Doors": [], "Windows": [], "Floors": []}
    }

def test_collada_dae_exporter(dummy_geometry):
    dae_str = generate_collada_dae(dummy_geometry)
    assert "<COLLADA" in dae_str
    assert "Wall_1" in dae_str
    assert "library_geometries" in dae_str

def test_kmz_exporter(dummy_geometry):
    kmz_bytes = generate_kmz_bytes(dummy_geometry, "test_model")
    assert len(kmz_bytes) > 0
    # Check PK zip header bytes
    assert kmz_bytes[:2] == b"PK"

def test_skp_exporter_fallback(dummy_geometry):
    file_bytes, filename, mime, is_fallback, reason = export_skp_with_fallback(dummy_geometry, "house")
    assert len(file_bytes) > 0
    assert filename.endswith(".kmz") or filename.endswith(".skp")
    assert is_fallback in (True, False)
