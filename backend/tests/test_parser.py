import ezdxf
import pytest
from app.parser import parse_dxf_stream, DXFParseException
from sample_dxfs.generator import create_sample_dxf
import os
import tempfile


def test_dxg_file_rejected_with_clear_error():
    with pytest.raises(DXFParseException) as exc_info:
        parse_dxf_stream(b"dummy dxg bytes", "floorplan.dxg")
    assert exc_info.value.code == "UNSUPPORTED_DXG"
    assert exc_info.value.message == "Export as DXF from AutoCAD/LibreCAD first"


def test_mm_units_and_insert_blocks_normalized():
    doc = ezdxf.new("AC1027")
    doc.header["$INSUNITS"] = 4  # millimeters
    blk = doc.blocks.new("DOOR_900")
    blk.add_line((0, 0), (900, 0))
    blk.add_arc((0, 0), 900, 0, 90)
    msp = doc.modelspace()
    msp.add_line((0, 0), (5000, 0), dxfattribs={"layer": "A-WALL-EXTR"})
    msp.add_blockref("DOOR_900", (1000, 0), dxfattribs={"layer": "0"})

    with tempfile.NamedTemporaryFile(suffix=".dxf", delete=False) as tmp:
        tmp_name = tmp.name
    try:
        doc.saveas(tmp_name)
        with open(tmp_name, "rb") as f:
            parsed = parse_dxf_stream(f.read(), "mm_blocks.dxf")
        assert parsed["units"] == "m"
        assert parsed["source_units"] == "mm"
        assert "DOOR_900" in parsed["summary"]["blocks"]
        assert abs(parsed["summary"]["width"] - 5.0) < 1e-2
    finally:
        if os.path.exists(tmp_name):
            os.remove(tmp_name)

def test_empty_file_fails():
    with pytest.raises(DXFParseException) as exc_info:
        parse_dxf_stream(b"", "empty.dxf")
    assert exc_info.value.code == "EMPTY_FILE"

def test_corrupt_file_fails():
    with pytest.raises(DXFParseException) as exc_info:
        parse_dxf_stream(b"THIS IS NOT A VALID DXF FILE HEADER", "corrupt.dxf")
    assert exc_info.value.code in ("CORRUPT_DXF", "EMPTY_DXF")

def test_sample_dxf_parsing():
    with tempfile.NamedTemporaryFile(suffix=".dxf", delete=False) as tmp:
        tmp_name = tmp.name

    try:
        create_sample_dxf(tmp_name)
        with open(tmp_name, "rb") as f:
            dxf_bytes = f.read()

        parsed = parse_dxf_stream(dxf_bytes, "sample_house.dxf")

        assert "summary" in parsed
        assert "layers" in parsed
        summary = parsed["summary"]

        assert summary["total_entities"] > 0
        assert len(summary["layers"]) >= 4

        layer_names = [l["layer_name"] for l in summary["layers"]]
        assert "A-WALL-EXTR" in layer_names
        assert "A-DOOR" in layer_names
        assert "A-GLAZ-WNDW" in layer_names

    finally:
        if os.path.exists(tmp_name):
            os.remove(tmp_name)
