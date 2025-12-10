import streamlit as st
import pandas as pd
import polars as pl
import os
import pyreadstat
import shutil
from src.active_define.parser import DefineXMLParser
from src.active_define.transpiler import ActiveTranspiler

# --- CONFIGURATION ---
st.set_page_config(page_title="Active Define", page_icon="🧬", layout="wide")

# Helper: Generate Graphviz (DOT)
def generate_graphviz_for_domain(domain):
    dot = ['digraph G {']
    dot.append('  rankdir=LR;')
    dot.append('  node [shape=box, style=filled, fontname="Helvetica"];')
    dot.append(f'  root [label="{domain.name} Domain", fillcolor="#ff9f43", color="white"];')

    for item in domain.items:
        if item.value_level_metadata:
            var_id = f"VAR_{item.name}"
            dot.append(f'  {var_id} [label="{item.name}", fillcolor="#54a0ff", color="white"];')
            dot.append(f'  root -> {var_id};')
            
            for i, case in enumerate(item.value_level_metadata[:8]): 
                case_id = f"CASE_{item.name}_{i}"
                label = case.name
                if case.where_clause:
                    check = case.where_clause[0]
                    val_str = str(check.values[0]).replace("'", "")
                    edge_label = f"== {val_str}"
                else:
                    edge_label = "Default"
                
                dot.append(f'  {case_id} [label="{label}", fillcolor="#c8d6e5", shape=ellipse];')
                dot.append(f'  {var_id} -> {case_id} [label="{edge_label}", fontsize=10];')
            
            if len(item.value_level_metadata) > 8:
                dot.append(f'  more_{item.name} [label="...and {len(item.value_level_metadata)-8} more", shape=plaintext];')
                dot.append(f'  {var_id} -> more_{item.name} [style=dashed];')
                
    dot.append('}')
    return "\n".join(dot)

def save_uploaded_file(uploaded_file):
    if not os.path.exists("temp"):
        os.makedirs("temp")
    file_path = os.path.join("temp", uploaded_file.name)
    with open(file_path, "wb") as f:
        f.write(uploaded_file.getbuffer())
    return file_path

# --- SIDEBAR ---
st.sidebar.header("📂 Data Ingestion")
uploaded_xml = st.sidebar.file_uploader("Upload define.xml", type=["xml"])
uploaded_xpt = st.sidebar.file_uploader("Upload Dataset (.xpt)", type=["xpt"])
st.sidebar.markdown("---")
st.sidebar.info("💡 **Tip:** Use `data/define.xml` and `data/lb.xpt`.")

# --- MAIN APP ---
st.title("🧬 Active Define: The Clinical Semantic Layer")

if uploaded_xml and uploaded_xpt:
    # 1. LOAD & PARSE
    xml_path = save_uploaded_file(uploaded_xml)
    xpt_path = save_uploaded_file(uploaded_xpt)

    try:
        parser = DefineXMLParser(xml_path)
        study = parser.parse()
        st.success(f"Protocol **{study.protocol_name}** Loaded")
    except Exception as e:
        st.error(f"XML Error: {e}")
        st.stop()

    filename = uploaded_xpt.name.lower().replace(".xpt", "").upper()
    target_domain = next((d for d in study.domains if d.name == filename), None)
    
    if not target_domain:
        st.warning(f"File `{filename}` not found in Define. Defaulting to 'LB'.")
        target_domain = next((d for d in study.domains if d.name == "LB"), None)

    # 2. VISUALIZE BLUEPRINT
    st.subheader("1️⃣ The Logic Blueprint")
    if target_domain:
        st.graphviz_chart(generate_graphviz_for_domain(target_domain))

    # 3. EXECUTE ENGINE
    st.markdown("---")
    st.subheader(f"2️⃣ Execution Engine ({target_domain.name})")
    
    try:
        df, meta = pyreadstat.read_xport(xpt_path)
        pl_df = pl.from_pandas(df)
    except:
        st.error("Failed to read XPT file.")
        st.stop()

    driver_var = next((i for i in target_domain.items if i.value_level_metadata), None)
    
    if driver_var:
        st.info(f"**Semantic Driver Detected:** `{driver_var.name}`")
        
        transpiler = ActiveTranspiler()
        results = []
        master_mask = pl.lit(False)
        progress_bar = st.progress(0)
        
        # Execute logic for each definition
        for idx, sub_def in enumerate(driver_var.value_level_metadata):
            filter_expr = transpiler.compile_filter(sub_def.where_clause)
            master_mask = master_mask | filter_expr
            subset = pl_df.filter(filter_expr)
            
            res_col = next((c for c in subset.columns if "STRESN" in c), None)
            mean_val = subset[res_col].mean() if res_col else 0
            
            results.append({
                "Parameter": sub_def.name,
                "Logic Rule": f"{sub_def.where_clause[0].values[0]}" if sub_def.where_clause else "Global",
                "Rows Matched": len(subset),
                f"Mean ({res_col})": round(mean_val, 2) if mean_val else 0
            })
            progress_bar.progress((idx + 1) / len(driver_var.value_level_metadata))
        
        # 4. RESULTS & DRIFT
        res_df = pd.DataFrame(results)
        drift_df = pl_df.filter(~master_mask)
        drift_count = len(drift_df)
        
        # Top Level Metrics (Formatted with commas)
        c1, c2, c3 = st.columns(3)
        c1.metric("Total Records", f"{len(pl_df):,}")
        c2.metric("Validated Records", f"{res_df['Rows Matched'].sum():,}")
        
        # Drift Metric: Red if drift exists, otherwise normal
        drift_label = "Metadata Drift (Unmatched)"
        if drift_count > 0:
            c3.metric(drift_label, f"{drift_count:,}") # No delta arrow, just the number
            st.error(f"🚨 **Drift Detected:** {drift_count} rows do not match any definition in `define.xml`.")
        else:
            c3.metric(drift_label, "0")
            st.success("✅ Clean Dataset: No drift detected.")

        # 5. INSPECTORS
        tab1, tab2, tab3 = st.tabs(["📊 Validated Summary", "🔍 Interactive Inspector", "🚨 Drift Analysis"])
        
        with tab1:
            st.dataframe(res_df, width="stretch")
            
        with tab2:
            st.markdown("### Drill Down into Validated Data")
            if not res_df.empty:
                selected_param = st.selectbox("Select Parameter to View:", res_df["Parameter"].unique())
                
                # Re-run filter for display
                selected_def = next(d for d in driver_var.value_level_metadata if d.name == selected_param)
                final_filter = transpiler.compile_filter(selected_def.where_clause)
                drill_df = pl_df.filter(final_filter).to_pandas()
                
                st.write(f"Showing **{len(drill_df):,}** rows for **{selected_param}**")
                st.dataframe(drill_df.head(100), width="stretch")

        with tab3:
            if drift_count > 0:
                st.markdown(f"### Root Cause Analysis")
                st.markdown(f"These rows failed because their `{driver_var.name}` value is not in the metadata.")
                
                if driver_var.name in drift_df.columns:
                    bad_values = drift_df.select(pl.col(driver_var.name)).unique().to_pandas()
                    st.write("#### Offending Values found in Data:")
                    st.dataframe(bad_values, width="stretch")
                    
                    st.markdown("#### Raw Drift Data (First 100 rows):")
                    st.dataframe(drift_df.head(100).to_pandas(), width="stretch")
            else:
                st.info("No drift to analyze.")

    else:
        st.warning("No complex logic found.")
        st.dataframe(pl_df.head(), width="stretch")

else:
    st.info("👈 Upload your files to start.")