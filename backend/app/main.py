import io
import os
import logging
from typing import Dict, List, Any, Optional
from fastapi import FastAPI, UploadFile, File, HTTPException, BackgroundTasks, Body
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import Response, JSONResponse, StreamingResponse
from pydantic import BaseModel

from app.parser import parse_dxf_stream, DXFParseException
from app.classifier import classify_layers_with_gemini
from app.geometry import build_3d_geometry
from app.exporters.dae_exporter import generate_collada_dae
from app.exporters.kmz_exporter import generate_kmz_bytes
from app.exporters.skp_exporter import export_skp_with_fallback
from app.jobs import create_job, get_job, update_job_status, JobStatus

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(name)s: %(message)s")
logger = logging.getLogger("cad2bim.main")

app = FastAPI(
    title="CAD2BIM API - DXF to SketchUp Converter",
    description="AutoCAD 2D DXF floor plan parser, AI layer classifier, and 3D SketchUp model generator.",
    version="1.0.0"
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Exception Handler for Structured Errors
@app.exception_handler(DXFParseException)
async def dxf_exception_handler(request, exc: DXFParseException):
    return JSONResponse(
        status_code=400,
        content={
            "error": True,
            "code": exc.code,
            "message": exc.message
        }
    )

@app.exception_handler(Exception)
async def generic_exception_handler(request, exc: Exception):
    logger.error(f"Unhandled exception on {request.url}: {exc}", exc_info=True)
    return JSONResponse(
        status_code=500,
        content={
            "error": True,
            "code": "INTERNAL_SERVER_ERROR",
            "message": str(exc)
        }
    )

# Pydantic Schemas
class LayerMappingItem(BaseModel):
    layer_name: str
    category: str
    subtype: Optional[str] = "none"
    confidence: Optional[float] = 1.0
    inferred_height: float = 2.8

class ExtrudeRequest(BaseModel):
    parsed_dxf: Dict[str, Any]
    layer_mappings: List[LayerMappingItem]

class ExportRequest(BaseModel):
    geometry_data: Dict[str, Any]
    filename_stem: Optional[str] = "sketchup_model"

@app.get("/")
def read_root():
    return {
        "status": "online",
        "service": "CAD2BIM SketchUp Converter API",
        "version": "1.0.0",
        "supported_outputs": [".skp", ".dae", ".kmz"]
    }

@app.post("/api/upload")
async def upload_dxf(file: UploadFile = File(...)):
    """
    Step 1: Upload 2D DXF file -> validate .dxf extension -> parse modelspace with ezdxf
    -> classify layers/blocks (rules first, Gemini only for ambiguous) -> build 3D geometry.
    """
    filename = (file.filename or "uploaded.dxf").strip()
    logger.info(f"Received upload: {filename}")

    ext = os.path.splitext(filename)[1].lower()
    if ext == ".dxg":
        raise DXFParseException("UNSUPPORTED_DXG", "Export as DXF from AutoCAD/LibreCAD first")
    if ext != ".dxf":
        raise DXFParseException(
            "UNSUPPORTED_FILE_TYPE",
            "Only .dxf files are supported. Export as DXF from AutoCAD/LibreCAD first.",
        )

    file_bytes = await file.read()

    parsed = parse_dxf_stream(file_bytes, filename=filename)
    compact_summary = parsed["summary"]

    # Classify layers & blocks (rules first, Gemini only for ambiguous)
    ai_mappings = classify_layers_with_gemini(compact_summary)

    # 3D Extrusion with door/window wall openings
    geometry_data = build_3d_geometry(parsed, ai_mappings)
    logger.info(
        f"Uploaded '{filename}' -> total_meshes={geometry_data['total_meshes']}, "
        f"total_vertices={geometry_data.get('total_vertices', 0)}, "
        f"bbox={geometry_data.get('bbox')}"
    )

    return {
        "error": False,
        "filename": filename,
        "units": parsed["units"],
        "bbox": parsed["bbox"],
        "summary": compact_summary,
        "ai_mappings": ai_mappings,
        "parsed_dxf": parsed,
        "geometry_data": geometry_data
    }

@app.post("/api/classify")
def classify_layers(summary: Dict[str, Any] = Body(...)):
    """
    Step 2: Re-trigger AI layer classification on summary JSON.
    """
    mappings = classify_layers_with_gemini(summary)
    return {"error": False, "mappings": mappings}

@app.post("/api/extrude")
def extrude_geometry(req: ExtrudeRequest):
    """
    Step 3: Deterministic 3D extrusion given confirmed layer mappings.
    """
    layer_mappings_dicts = [m.model_dump() for m in req.layer_mappings]
    geometry_data = build_3d_geometry(req.parsed_dxf, layer_mappings_dicts)
    return {"error": False, "geometry_data": geometry_data}

@app.post("/api/export/dae")
def export_dae(req: ExportRequest):
    """Export 3D geometry as Collada .dae string/file."""
    dae_str = generate_collada_dae(req.geometry_data)
    filename = f"{req.filename_stem}.dae"
    return Response(
        content=dae_str,
        media_type="application/xml",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'}
    )

@app.post("/api/export/kmz")
def export_kmz(req: ExportRequest):
    """Export 3D geometry as zipped .kmz package."""
    kmz_bytes = generate_kmz_bytes(req.geometry_data, model_name=req.filename_stem or "cad2bim_model")
    filename = f"{req.filename_stem}.kmz"
    return Response(
        content=kmz_bytes,
        media_type="application/vnd.google-earth.kmz",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'}
    )

@app.post("/api/export/skp")
def export_skp(req: ExportRequest):
    """
    Export 3D geometry as native .skp (or graceful fallback to .kmz if native SDK unavailable).
    Returns file payload with warning header if fallback occurred.
    """
    file_bytes, filename, mime_type, is_fallback, reason = export_skp_with_fallback(
        req.geometry_data, filename_stem=req.filename_stem or "sketchup_model"
    )

    headers = {
        "Content-Disposition": f'attachment; filename="{filename}"',
        "X-Export-Fallback": "true" if is_fallback else "false"
    }
    if is_fallback:
        headers["X-Export-Fallback-Reason"] = reason

    return Response(content=file_bytes, media_type=mime_type, headers=headers)

@app.get("/api/jobs/{job_id}")
def check_job_status(job_id: str):
    job = get_job(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job ID not found")
    return job
