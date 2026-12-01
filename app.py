import streamlit as st
import numpy as np
import pandas as pd
from PIL import Image, ImageDraw
from streamlit_drawable_canvas import st_canvas
import colorsys

st.set_page_config(page_title="Image Plot Digitizer", layout="wide")
st.title("Image Plot Digitizer")

# ---------- Session State ----------
if "datasets" not in st.session_state:
    st.session_state.datasets = {}          # name -> list of (px, py, x, y)
if "colors" not in st.session_state:
    st.session_state.colors = {}
if "current" not in st.session_state:
    st.session_state.current = None
if "cal" not in st.session_state:
    st.session_state.cal = {
        "origin": None, "xpt": None, "ypt": None,
        "xval": 1.0, "yval": 1.0,
        "xlog": False, "ylog": False
    }
if "mode" not in st.session_state:
    st.session_state.mode = "calibrate"
if "step" not in st.session_state:
    st.session_state.step = 0
if "xlab" not in st.session_state:
    st.session_state.xlab = "x"
if "ylab" not in st.session_state:
    st.session_state.ylab = "y"
if "img" not in st.session_state:
    st.session_state.img = None
if "canvas_key" not in st.session_state:
    st.session_state.canvas_key = 0

def next_color(i):
    h = (i * 0.618) % 1
    r, g, b = colorsys.hsv_to_rgb(h, 0.85, 0.95)
    return f"#{int(r*255):02x}{int(g*255):02x}{int(b*255):02x}"

def to_data(px, py):
    c = st.session_state.cal
    if not (c["origin"] and c["xpt"] and c["ypt"]):
        return None, None
    ox, oy = c["origin"]
    xx, xy = c["xpt"]
    yx, yy = c["ypt"]
    dx = xx - ox
    dy = yy - oy
    if abs(dx) < 5 or abs(dy) < 5:
        return None, None
    rx = (px - ox) / dx
    ry = (py - oy) / dy
    x = c["xval"] * rx
    y = c["yval"] * ry
    if c["xlog"]:
        x = 10 ** x
    if c["ylog"]:
        y = 10 ** y
    return x, y

def make_csv():
    if not st.session_state.datasets:
        return None
    names = list(st.session_state.datasets.keys())
    maxlen = max((len(pts) for pts in st.session_state.datasets.values()), default=0)
    if maxlen == 0:
        return None
    row1 = []
    for n in names:
        row1 += [n, ""]
    row1 = row1[:-1]
    row2 = []
    for _ in names:
        row2 += [st.session_state.xlab, st.session_state.ylab]
    lines = [",".join(row1), ",".join(row2)]
    for i in range(maxlen):
        row = []
        for n in names:
            pts = st.session_state.datasets[n]
            if i < len(pts):
                row += [f"{pts[i][2]:.6g}", f"{pts[i][3]:.6g}"]
            else:
                row += ["", ""]
        lines.append(",".join(row))
    return "\n".join(lines)

# ---------- Sidebar ----------
with st.sidebar:
    st.header("1. Upload")
    f = st.file_uploader("Image", type=["png", "jpg", "jpeg", "gif", "tif", "tiff"])
    if f:
        st.session_state.img = Image.open(f).convert("RGB")

    st.header("2. Labels")
    st.session_state.xlab = st.text_input("X label", st.session_state.xlab)
    st.session_state.ylab = st.text_input("Y label", st.session_state.ylab)

    st.header("3. Calibration")
    c1, c2 = st.columns(2)
    st.session_state.cal["xlog"] = c1.checkbox("X log", st.session_state.cal["xlog"])
    st.session_state.cal["ylog"] = c2.checkbox("Y log", st.session_state.cal["ylog"])
    st.session_state.cal["xval"] = st.number_input("X value at X-point", value=float(st.session_state.cal["xval"]))
    st.session_state.cal["yval"] = st.number_input("Y value at Y-point", value=float(st.session_state.cal["yval"]))

    if st.button("Reset Calibration"):
        st.session_state.cal["origin"] = None
        st.session_state.cal["xpt"] = None
        st.session_state.cal["ypt"] = None
        st.session_state.step = 0
        st.session_state.mode = "calibrate"
        st.session_state.canvas_key += 1
        st.rerun()

    st.header("4. Datasets")

    new_name = st.text_input("New dataset name")
    if st.button("Add dataset") and new_name.strip():
        n = new_name.strip()
        if n not in st.session_state.datasets:
            st.session_state.datasets[n] = []
            st.session_state.colors[n] = next_color(len(st.session_state.datasets))
            st.session_state.current = n
            st.rerun()

    if st.session_state.datasets:
        opts = list(st.session_state.datasets.keys())
        cur = st.session_state.current if st.session_state.current in opts else opts[0]
        st.session_state.current = st.selectbox("Active dataset", opts, index=opts.index(cur))

        # Simple buttons, no columns
        if st.button("Undo last point"):
            pts = st.session_state.datasets.get(st.session_state.current, [])
            if pts:
                pts.pop()
                st.session_state.canvas_key += 1
                st.rerun()

        if st.button("Delete dataset"):
            name = st.session_state.current
            st.session_state.datasets.pop(name, None)
            st.session_state.colors.pop(name, None)
            st.session_state.current = next(iter(st.session_state.datasets), None)
            st.session_state.canvas_key += 1
            st.rerun()

    st.header("Zoom & Pan")
    zoom = st.slider("Zoom level", 0.01, 5.0, 1.0, 0.01)
    pan_x = st.slider("Pan X", 0.0, 1.0, 0.0, 0.01)
    pan_y = st.slider("Pan Y", 0.0, 1.0, 0.0, 0.01)

# ---------- Main ----------
if st.session_state.img is None:
    st.info("Upload an image to start")
    st.stop()

# Draw points on a copy of the image
display_img = st.session_state.img.copy()
draw = ImageDraw.Draw(display_img)

# Calibration points
if st.session_state.cal["origin"]:
    ox, oy = st.session_state.cal["origin"]
    draw.ellipse((ox-7, oy-7, ox+7, oy+7), fill="lime")
if st.session_state.cal["xpt"]:
    xx, xy = st.session_state.cal["xpt"]
    draw.ellipse((xx-7, xy-7, xx+7, xy+7), fill="cyan")
if st.session_state.cal["ypt"]:
    yx, yy = st.session_state.cal["ypt"]
    draw.ellipse((yx-7, yy-7, yx+7, yy+7), fill="magenta")

# Data points
for name, pts in st.session_state.datasets.items():
    color = st.session_state.colors.get(name, "#ff0000")
    for p in pts:
        px, py = p[0], p[1]
        draw.ellipse((px-5, py-5, px+5, py+5), fill=color)

# Status
if st.session_state.mode == "calibrate":
    msgs = ["Click the ORIGIN", "Click a point on the X-axis", "Click a point on the Y-axis"]
    st.warning(f"Calibration {st.session_state.step+1}/3 — {msgs[st.session_state.step]}")
else:
    st.success(f"Digitizing — **{st.session_state.current}**")

# Original image size
img_w, img_h = st.session_state.img.size

# Base display size
base_w, base_h = 1000, 700

# Calculate the visible region based on zoom and pan
view_w = img_w / zoom
view_h = img_h / zoom

# Pan offsets (0 to 1)
offset_x = pan_x * (img_w - view_w)
offset_y = pan_y * (img_h - view_h)

# Crop the image to the zoomed region
left = int(offset_x)
top = int(offset_y)
right = int(offset_x + view_w)
bottom = int(offset_y + view_h)

cropped = st.session_state.img.crop((left, top, right, bottom))
display_img = cropped.resize((base_w, base_h))

# Scale factor from original image → display
scale_x = base_w / view_w
scale_y = base_h / view_h

# Draw points (convert original pixel coords into the cropped view)
draw = ImageDraw.Draw(display_img)

def to_display(px, py):
    # Convert original image coordinates into the current zoomed view
    dx = (px - offset_x) * scale_x
    dy = (py - offset_y) * scale_y
    return dx, dy

# Calibration points
if st.session_state.cal["origin"]:
    dx, dy = to_display(*st.session_state.cal["origin"])
    if 0 <= dx <= base_w and 0 <= dy <= base_h:
        draw.ellipse((dx-7, dy-7, dx+7, dy+7), fill="lime")
if st.session_state.cal["xpt"]:
    dx, dy = to_display(*st.session_state.cal["xpt"])
    if 0 <= dx <= base_w and 0 <= dy <= base_h:
        draw.ellipse((dx-7, dy-7, dx+7, dy+7), fill="cyan")
if st.session_state.cal["ypt"]:
    dx, dy = to_display(*st.session_state.cal["ypt"])
    if 0 <= dx <= base_w and 0 <= dy <= base_h:
        draw.ellipse((dx-7, dy-7, dx+7, dy+7), fill="magenta")

# Data points
for name, pts in st.session_state.datasets.items():
    color = st.session_state.colors.get(name, "#ff0000")
    for p in pts:
        dx, dy = to_display(p[0], p[1])
        if 0 <= dx <= base_w and 0 <= dy <= base_h:
            draw.ellipse((dx-5, dy-5, dx+5, dy+5), fill=color)

    # Canvas using the resized image
canvas = st_canvas(
        fill_color="rgba(0,0,0,0)",
        stroke_width=1,
        stroke_color="#ff0000",
        background_image=display_img,
        update_streamlit=True,
        height=base_h,
        width=base_w,
        drawing_mode="point",
        point_display_radius=3,
        key=f"c_{st.session_state.canvas_key}",
    )

# Process click — only accept a fresh single click
if canvas.json_data and canvas.json_data.get("objects"):
    objects = canvas.json_data["objects"]
    if len(objects) == 1:
        last = objects[0]
        # Canvas coordinates → original image coordinates
        orig_px = offset_x + (last["left"] / scale_x)
        orig_py = offset_y + (last["top"] / scale_y)

        if st.session_state.mode == "calibrate":
            if st.session_state.step == 0:
                st.session_state.cal["origin"] = (orig_px, orig_py)
                st.session_state.step = 1
            elif st.session_state.step == 1:
                st.session_state.cal["xpt"] = (orig_px, orig_py)
                st.session_state.step = 2
            elif st.session_state.step == 2:
                st.session_state.cal["ypt"] = (orig_px, orig_py)
                st.session_state.mode = "digitize"
                st.session_state.step = 0
            st.session_state.canvas_key += 1
            st.rerun()
        else:
            # Digitize mode
            if st.session_state.current:
                x, y = to_data(orig_px, orig_py)
                if x is not None:
                    st.session_state.datasets[st.session_state.current].append((orig_px, orig_py, x, y))
            st.session_state.canvas_key += 1
            st.rerun()

# ---------- Inverse transform: data values → pixel coordinates ----------
def data_to_pixel(x, y):
    c = st.session_state.cal
    if not (c["origin"] and c["xpt"] and c["ypt"]):
        return 100, 100
    
    ox, oy = c["origin"]
    xx, xy = c["xpt"]
    yx, yy = c["ypt"]
    
    dx = xx - ox
    dy = yy - oy
    if abs(dx) < 5 or abs(dy) < 5:
        return 100, 100
    
    # Reverse the log if needed
    x_val = x
    y_val = y
    if c["xlog"] and x > 0:
        x_val = np.log10(x)
    if c["ylog"] and y > 0:
        y_val = np.log10(y)
    
    # Relative position
    rx = x_val / c["xval"] if c["xval"] != 0 else 0
    ry = y_val / c["yval"] if c["yval"] != 0 else 0
    
    px = ox + rx * dx
    py = oy + ry * dy
    return px, py

# ---------- Editable table ----------
st.subheader("Digitized Points")

if st.session_state.datasets and st.session_state.current:
    name = st.session_state.current
    pts = st.session_state.datasets[name]

    if pts:
        df = pd.DataFrame(
            [(p[2], p[3]) for p in pts],
            columns=[st.session_state.xlab, st.session_state.ylab]
        )

        edited_df = st.data_editor(
            df,
            use_container_width=True,
            num_rows="dynamic",
            key=f"editor_{name}"
        )

        # Check if anything changed
        if len(edited_df) != len(df) or not edited_df.equals(df):
            new_pts = []
            for _, row in edited_df.iterrows():
                x_new = float(row.iloc[0])
                y_new = float(row.iloc[1])
                px, py = data_to_pixel(x_new, y_new)
                new_pts.append((px, py, x_new, y_new))
            st.session_state.datasets[name] = new_pts
            st.session_state.canvas_key += 1
            st.rerun()
    else:
        st.caption("No points yet")
else:
    st.caption("Create a dataset first")

# Download
csv_data = make_csv()
if csv_data:
    st.download_button("Download CSV", csv_data, "digitized_data.csv", "text/csv")
