import xml.etree.ElementTree as ET
from xml.dom import minidom
import logging
from typing import Dict, List, Any

logger = logging.getLogger("cad2bim.exporter.dae")

def generate_collada_dae(geometry_data: Dict[str, Any]) -> str:
    """
    Generates a valid Collada 1.4.1 (.dae) XML document string from 3D geometry data.
    Organizes meshes into SketchUp node groups (Walls, Doors, Windows, Floors).
    """
    meshes = geometry_data.get("meshes", [])
    groups = geometry_data.get("groups", {})

    # Create root element
    COLLADA = ET.Element("COLLADA", {
        "xmlns": "http://www.collada.org/2005/11/COLLADASchema",
        "version": "1.4.1"
    })

    # Asset section
    asset = ET.SubElement(COLLADA, "asset")
    contributor = ET.SubElement(asset, "contributor")
    ET.SubElement(contributor, "authoring_tool").text = "CAD2BIM SketchUp Exporter v1.0"
    ET.SubElement(asset, "unit", {"name": "meter", "meter": "1.0"})
    ET.SubElement(asset, "up_axis").text = "Z_UP"

    # Library Materials & Effects
    lib_effects = ET.SubElement(COLLADA, "library_effects")
    lib_materials = ET.SubElement(COLLADA, "library_materials")

    # Collect materials
    material_map = {}
    for m in meshes:
        color_hex = m.get("color", "#a0a0a0")
        mat_id = f"mat_{color_hex.replace('#', '')}"
        effect_id = f"effect_{color_hex.replace('#', '')}"

        if mat_id not in material_map:
            material_map[mat_id] = color_hex

            # Effect
            effect = ET.SubElement(lib_effects, "effect", {"id": effect_id})
            profile = ET.SubElement(effect, "profile_COMMON")
            technique = ET.SubElement(profile, "technique", {"sid": "common"})
            phong = ET.SubElement(technique, "phong")

            # Hex to RGBA
            r = int(color_hex[1:3], 16) / 255.0 if len(color_hex) >= 7 else 0.8
            g = int(color_hex[3:5], 16) / 255.0 if len(color_hex) >= 7 else 0.8
            b = int(color_hex[5:7], 16) / 255.0 if len(color_hex) >= 7 else 0.8

            diffuse = ET.SubElement(phong, "diffuse")
            ET.SubElement(diffuse, "color", {"sid": "diffuse"}).text = f"{r:.3f} {g:.3f} {b:.3f} 1.0"

            # Material
            mat = ET.SubElement(lib_materials, "material", {"id": mat_id, "name": mat_id})
            ET.SubElement(mat, "instance_effect", {"url": f"#{effect_id}"})

    # Library Geometries
    lib_geometries = ET.SubElement(COLLADA, "library_geometries")

    for mesh in meshes:
        mesh_id = mesh["id"]
        geom = ET.SubElement(lib_geometries, "geometry", {"id": f"{mesh_id}-geom", "name": mesh["name"]})
        mesh_elem = ET.SubElement(geom, "mesh")

        # Position Source
        verts = mesh["vertices"]
        flat_verts = " ".join([f"{v[0]:.4f} {v[1]:.4f} {v[2]:.4f}" for v in verts])

        pos_src = ET.SubElement(mesh_elem, "source", {"id": f"{mesh_id}-positions"})
        float_arr = ET.SubElement(pos_src, "float_array", {
            "id": f"{mesh_id}-positions-array",
            "count": str(len(verts) * 3)
        })
        float_arr.text = flat_verts

        tech_common = ET.SubElement(pos_src, "technique_common")
        accessor = ET.SubElement(tech_common, "accessor", {
            "source": f"#{mesh_id}-positions-array",
            "count": str(len(verts)),
            "stride": "3"
        })
        ET.SubElement(accessor, "param", {"name": "X", "type": "float"})
        ET.SubElement(accessor, "param", {"name": "Y", "type": "float"})
        ET.SubElement(accessor, "param", {"name": "Z", "type": "float"})

        # Vertices
        vertices_elem = ET.SubElement(mesh_elem, "vertices", {"id": f"{mesh_id}-vertices"})
        ET.SubElement(vertices_elem, "input", {"semantic": "POSITION", "source": f"#{mesh_id}-positions"})

        # Triangles
        faces = mesh["faces"]
        color_hex = mesh.get("color", "#a0a0a0")
        mat_id = f"mat_{color_hex.replace('#', '')}"

        triangles = ET.SubElement(mesh_elem, "triangles", {
            "count": str(len(faces)),
            "material": mat_id
        })
        ET.SubElement(triangles, "input", {"semantic": "VERTEX", "source": f"#{mesh_id}-vertices", "offset": "0"})

        p_elem = ET.SubElement(triangles, "p")
        flat_faces = " ".join([f"{f[0]} {f[1]} {f[2]}" for f in faces])
        p_elem.text = flat_faces

    # Visual Scene & Node Hierarchy
    lib_scenes = ET.SubElement(COLLADA, "library_visual_scenes")
    vis_scene = ET.SubElement(lib_scenes, "visual_scene", {"id": "Scene", "name": "Scene"})

    root_node = ET.SubElement(vis_scene, "node", {"id": "ModelRoot", "name": "ModelRoot"})

    # Group hierarchy nodes (Walls, Doors, Windows, Floors)
    for group_name, mesh_ids in groups.items():
        if not mesh_ids:
            continue

        grp_node = ET.SubElement(root_node, "node", {"id": f"grp_{group_name}", "name": group_name})

        for mesh in meshes:
            if mesh["id"] in mesh_ids:
                m_node = ET.SubElement(grp_node, "node", {"id": mesh["id"], "name": mesh["name"]})
                color_hex = mesh.get("color", "#a0a0a0")
                mat_id = f"mat_{color_hex.replace('#', '')}"

                instance_geom = ET.SubElement(m_node, "instance_geometry", {"url": f"#{mesh['id']}-geom"})
                bind_mat = ET.SubElement(instance_geom, "bind_material")
                tech_mat = ET.SubElement(bind_mat, "technique_common")
                ET.SubElement(tech_mat, "instance_material", {"symbol": mat_id, "target": f"#{mat_id}"})

    # Scene binding
    scene_elem = ET.SubElement(COLLADA, "scene")
    ET.SubElement(scene_elem, "instance_visual_scene", {"url": "#Scene"})

    # Pretty print XML string
    xml_raw = ET.tostring(COLLADA, encoding="utf-8")
    reparsed = minidom.parseString(xml_raw)
    return reparsed.toprettyxml(indent="  ")
