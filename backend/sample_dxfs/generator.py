import ezdxf
import os

def create_sample_dxf(filename: str):
    doc = ezdxf.new(dxfversion='AC1027') # AutoCAD 2013
    doc.header['$INSUNITS'] = 6 # Meters
    msp = doc.modelspace()

    # Setup layers with standard architectural names & colors
    doc.layers.new(name='A-WALL-EXTR', dxfattribs={'color': 1}) # Red
    doc.layers.new(name='A-WALL-INTR', dxfattribs={'color': 2}) # Yellow
    doc.layers.new(name='A-DOOR', dxfattribs={'color': 3})      # Green
    doc.layers.new(name='A-GLAZ-WNDW', dxfattribs={'color': 4}) # Cyan
    doc.layers.new(name='A-FLOR-ROOM', dxfattribs={'color': 5}) # Blue
    doc.layers.new(name='A-ANNO-TEXT', dxfattribs={'color': 7}) # White

    # Outer wall rectangle (10m x 8m)
    outer_wall_pts = [(0, 0), (10, 0), (10, 8), (0, 8)]
    p1 = msp.add_lwpolyline(outer_wall_pts, dxfattribs={'layer': 'A-WALL-EXTR'})
    p1.close(True)

    # Inner wall offset rectangle (9.6m x 7.6m at offset 0.2m)
    inner_wall_pts = [(0.2, 0.2), (9.8, 0.2), (9.8, 7.8), (0.2, 7.8)]
    p2 = msp.add_lwpolyline(inner_wall_pts, dxfattribs={'layer': 'A-WALL-EXTR'})
    p2.close(True)

    # Interior partition wall (at x = 5)
    msp.add_line((5.0, 0.2), (5.0, 7.8), dxfattribs={'layer': 'A-WALL-INTR'})

    # Doors
    msp.add_line((2.0, 0.0), (2.9, 0.0), dxfattribs={'layer': 'A-DOOR'})
    msp.add_arc((2.0, 0.0), radius=0.9, start_angle=0, end_angle=90, dxfattribs={'layer': 'A-DOOR'})
    msp.add_line((5.0, 3.0), (5.0, 3.9), dxfattribs={'layer': 'A-DOOR'})

    # Windows
    msp.add_line((6.0, 0.0), (8.0, 0.0), dxfattribs={'layer': 'A-GLAZ-WNDW'})
    msp.add_line((3.0, 8.0), (5.0, 8.0), dxfattribs={'layer': 'A-GLAZ-WNDW'})

    # Room boundaries / floor slab
    room_1 = [(0.2, 0.2), (5.0, 0.2), (5.0, 7.8), (0.2, 7.8)]
    room_2 = [(5.0, 0.2), (9.8, 0.2), (9.8, 7.8), (5.0, 7.8)]
    r1 = msp.add_lwpolyline(room_1, dxfattribs={'layer': 'A-FLOR-ROOM'})
    r1.close(True)
    r2 = msp.add_lwpolyline(room_2, dxfattribs={'layer': 'A-FLOR-ROOM'})
    r2.close(True)

    # Annotations
    msp.add_text("LIVING ROOM", dxfattribs={'layer': 'A-ANNO-TEXT', 'height': 0.3}).set_placement((2.0, 4.0))
    msp.add_text("BEDROOM", dxfattribs={'layer': 'A-ANNO-TEXT', 'height': 0.3}).set_placement((7.0, 4.0))

    os.makedirs(os.path.dirname(filename), exist_ok=True)
    doc.saveas(filename)
    print(f"Generated sample DXF: {filename}")

if __name__ == "__main__":
    create_sample_dxf("c:/Users/user/Desktop/sketch up dub/backend/sample_dxfs/sample_house.dxf")
