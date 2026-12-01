import streamlit as st
import numpy as np
import pandas as pd
from PIL import Image
from streamlit_drawable_canvas import st_canvas
import io
import colorsys

st.set_page_config(page_title="Plot Digitizer", layout="wide")
st.title("📈 NE111 Plot Digitizer")

# ----------------------------
# Session State Initialization
# ----------------------------
if "datasets" not in st.session_state:
    st.session_state.datasets = {}          # {name: {"points": [(x,y), ...], "color": "#hex"}}
if "current_dataset" not in st.session_state:
    st.session_state.current_dataset = None
if "calibration" not in st.session_state:
    st.session_state.calibration = {
        "origin": None,      # (px, py)
        "x_point": None,     # (px, py)
        "y_point": None,     # (px, py)
        "x_value": 1.0,
        "y_value": 1.0,
        "x_log": False,
        "y_log": False,
    }
if "mode" not in st.session_state:
    st.session_state.mode = "calibrate"     # "calibrate" or "digitize"
if "cal_step" not in st.session_state:
    st.session_state.cal_step = 0           # 0=origin, 1=x, 2=y

# ----------------------------
# Helper functions
# ----------------------------
def get_next_color(index):
    """Generate distinct colors for datasets"""
    hue = (index * 0.618033988749895) % 1.0
    r, g, b = colorsys.hsv_to_rgb(hue, 0.85, 0.95)
    return f"#{int(r*255):02x}{int(g*255):02x}{int(b*255):02x}"

def pixel_to_data(px, py, calib, img_height):
    """Convert pixel coordinates to data coordinates (handles linear + log)"""
    ox, oy = calib["origin"]
    xx, xy = calib["x_point"]
    yx, yy = calib["y_point"]

    # Vector from origin to x-point and y-point
    dx = xx - ox
    dy = xy - oy
    # For y we usually go upward on image (so negative pixel y)
    # But we keep it general

    # Project the clicked point onto the axes
    # Simple orthogonal assumption (good enough for most plots)
    rel_x = (px - ox) / dx if abs(dx) > 1e-6 else 0
    rel_y = (oy - py) / (oy - yy) if abs(oy - yy) > 1e-6 else 0   # image y is inverted

    x_val = calib["x_value"] * rel_x
    y_val = calib["y_value"] * rel_y

    if calib["x_log"]:
        x_val = 10 ** x_val if x_val > 0 else np.nan
    if calib["y_log"]:
        y_val = 10 ** y_val if y_val > 0 else np.nan

    return x_val, y_val

def create_csv():
    """Create the exact CSV format required by the handout"""
    if not st.session_state.datasets:
        return None

    names = list(st.session_state.datasets.keys())
    max_points = max(len(d["points"]) for d in st.session_state.datasets.values())

    # First row: dataset names
    header1 = []
    for name in names:
        header1.extend([name, ""])
    header1 = header1[:-1]  # remove last empty

    # Second row: x-label y-label repeated
    x_label = st.session_state.get("x_label", "x")
    y_label = st.session_state.get("y_label", "y")
    header2 = []
    for _ in names:
        header2.extend([x_label, y_label])

    # Data rows
    rows = []
    for i in range(max_points):
        row = []
        for name in names:
            pts = st.session_state.datasets[name]["points"]
            if i < len(pts):
                row.extend([pts[i][0], pts[i][1]])
            else:
                row.extend(["", ""])
        rows.append(row)

    # Build dataframe-like structure
    df = pd.DataFrame(rows)
    # We will write it manually to match the required format exactly
    output = io.StringIO()
    output.write(",".join(str(h) for h in header1) + "\n")
    output.write(",".join(str(h) for h in header2) + "\n")
    for row in rows:
        output.write(",".join("" if v == "" else f"{v:.6g}" for v in row) + "\n")
    return output.getvalue()

# ----------------------------
# Sidebar Controls
# ----------------------------
with st.sidebar:
    st.header("1. Upload Image")
    uploaded_file = st.file_uploader(
        "Choose an image",
        type=["png", "jpg", "jpeg", "gif", "tiff", "tif"]
    )

    if uploaded_file:
        image = Image.open(uploaded_file).convert("RGB")
        st.session_state.image = image
        st.image(image, caption="Uploaded image", use_container_width=True)

    st.divider()
    st.header("2. Axis Labels")
    st.session_state.x_label = st.text_input("X-axis label", value="x")
    st.session_state.y_label = st.text_input("Y-axis label", value="y")

    st.divider()
    st.header("3. Calibration")
    col1, col2 = st.columns(2)
    with col1:
        st.session_state.calibration["x_log"] = st.checkbox("X is logarithmic")
    with col2:
        st.session_state.calibration["y_log"] = st.checkbox("Y is logarithmic")

    st.session_state.calibration["x_value"] = st.number_input(
        "X-axis value at the X-point you will click", value=1.0, format="%.6g"
    )
    st.session_state.calibration["y_value"] = st.number_input(
        "Y-axis value at the Y-point you will click", value=1.0, format="%.6g"
    )

    if st.button("Reset Calibration"):
        st.session_state.calibration["origin"] = None
        st.session_state.calibration["x_point"] = None
        st.session_state.calibration["y_point"] = None
        st.session_state.cal_step = 0
        st.session_state.mode = "calibrate"
        st.rerun()

    st.divider()
    st.header("4. Datasets")
    new_name = st.text_input("New dataset name")
    if st.button("Add Dataset") and new_name:
        if new_name not in st.session_state.datasets:
            idx = len(st.session_state.datasets)
            st.session_state.datasets[new_name] = {
                "points": [],
                "color": get_next_color(idx)
            }
            st.session_state.current_dataset = new_name
            st.success(f"Added dataset: {new_name}")
            st.rerun()

    if st.session_state.datasets:
        st.session_state.current_dataset = st.selectbox(
            "Active dataset",
            list(st.session_state.datasets.keys()),
            index=list(st.session_state.datasets.keys()).index(st.session_state.current_dataset)
            if st.session_state.current_dataset in st.session_state.datasets else 0
        )

        if st.button("Delete Current Dataset"):
            del st.session_state.datasets[st.session_state.current_dataset]
            st.session_state.current_dataset = next(iter(st.session_state.datasets), None)
            st.rerun()

        if st.button("Undo Last Point") and st.session_state.current_dataset:
            pts = st.session_state.datasets[st.session_state.current_dataset]["points"]
            if pts:
                pts.pop()
                st.rerun()

# ----------------------------
# Main Area
# ----------------------------
if "image" not in st.session_state:
    st.info("← Upload an image in the sidebar to begin")
    st.stop()

image = st.session_state.image
img_width, img_height = image.size

# Status messages
if st.session_state.mode == "calibrate":
    steps = ["Click the **ORIGIN** (0,0)", "Click a known point on the **X-axis**", "Click a known point on the **Y-axis**"]
    st.warning(f"Calibration step {st.session_state.cal_step + 1}/3: {steps[st.session_state.cal_step]}")
else:
    st.success(f"Digitizing mode — Active dataset: **{st.session_state.current_dataset}**")

# Canvas for clicking
canvas_result = st_canvas(
    fill_color="rgba(255, 165, 0, 0.3)",
    stroke_width=2,
    stroke_color="#FF0000",
    background_image=image,
    update_streamlit=True,
    height=min(700, img_height),
    width=min(1000, img_width),
    drawing_mode="point",
    point_display_radius=4,
    key="canvas",
)

# Process clicks
if canvas_result.json_data is not None:
    objects = canvas_result.json_data["objects"]
    if objects:
        last = objects[-1]
        px = last["left"]
        py = last["top"]

        if st.session_state.mode == "calibrate":
            if st.session_state.cal_step == 0:
                st.session_state.calibration["origin"] = (px, py)
                st.session_state.cal_step = 1
                st.rerun()
            elif st.session_state.cal_step == 1:
                st.session_state.calibration["x_point"] = (px, py)
                st.session_state.cal_step = 2
                st.rerun()
            elif st.session_state.cal_step == 2:
                st.session_state.calibration["y_point"] = (px, py)
                st.session_state.mode = "digitize"
                st.session_state.cal_step = 0
                st.success("Calibration complete! Now add datasets and click points.")
                st.rerun()
        else:
            # Digitize mode
            if st.session_state.current_dataset is None:
                st.error("Please create a dataset first")
            else:
                x_data, y_data = pixel_to_data(px, py, st.session_state.calibration, img_height)
                st.session_state.datasets[st.session_state.current_dataset]["points"].append((x_data, y_data))
                st.rerun()

# Show current points
st.subheader("Digitized Points")
if st.session_state.datasets:
    for name, data in st.session_state.datasets.items():
        st.markdown(f"**{name}** (color: {data['color']}) — {len(data['points'])} points")
        if data["points"]:
            df = pd.DataFrame(data["points"], columns=[st.session_state.x_label, st.session_state.y_label])
            st.dataframe(df, use_container_width=True)

# CSV Download
csv_data = create_csv()
if csv_data:
    st.download_button(
        label="⬇️ Download CSV",
        data=csv_data,
        file_name="digitized_data.csv",
        mime="text/csv"
    )
