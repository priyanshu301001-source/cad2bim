import io
import zipfile
import logging
from typing import Dict, Any
from .dae_exporter import generate_collada_dae

logger = logging.getLogger("cad2bim.exporter.kmz")

def generate_kmz_bytes(geometry_data: Dict[str, Any], model_name: str = "cad2bim_model") -> bytes:
    """
    Generates a zipped .kmz file containing the Collada .dae model and doc.kml index.
    Guarantees native direct drag-and-drop import into Trimble SketchUp.
    """
    dae_xml_str = generate_collada_dae(geometry_data)

    kml_content = f"""<?xml version="1.0" encoding="UTF-8"?>
<kml xmlns="http://www.opengis.net/kml/2.2">
  <Folder>
    <name>{model_name}</name>
    <Placemark>
      <name>{model_name}</name>
      <Model id="model_1">
        <altitudeMode>relativeToGround</altitudeMode>
        <Location>
          <longitude>0.0</longitude>
          <latitude>0.0</latitude>
          <altitude>0.0</altitude>
        </Location>
        <Orientation>
          <heading>0.0</heading>
          <tilt>0.0</tilt>
          <roll>0.0</roll>
        </Orientation>
        <Scale>
          <x>1.0</x>
          <y>1.0</y>
          <z>1.0</z>
        </Scale>
        <Link>
          <href>models/model.dae</href>
        </Link>
      </Model>
    </Placemark>
  </Folder>
</kml>
"""

    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, mode='w', compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("doc.kml", kml_content)
        zf.writestr("models/model.dae", dae_xml_str)

    buffer.seek(0)
    return buffer.getvalue()
