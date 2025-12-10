import polars as pl
import pandas as pd
import pyreadstat
from src.active_define.parser import DefineXMLParser
from src.active_define.transpiler import ActiveTranspiler

def main():
    print("⚙️  Initializing Active Define Engine...")
    
    # 1. Load the Graph (Metadata)
    parser = DefineXMLParser("data/define.xml")
    study = parser.parse()
    
    # 2. Focus on Vital Signs (VS)
    vs_meta = next((d for d in study.domains if d.name == "VS"), None)
    if not vs_meta:
        print("❌ Error: VS Domain not found.")
        return

    # 3. Find the VLM Controller (VSTESTCD)
    vstestcd = next((i for i in vs_meta.items if i.value_level_metadata), None)
    if not vstestcd:
        print("❌ Error: No VLM found in VS domain.")
        return

    print(f"✅ Loaded Semantic Rules for {vs_meta.name}. Found {len(vstestcd.value_level_metadata)} Definitions.")

    # 4. Load the Data (ROBUST METHOD)
    print("\n💾 Loading Raw Data (vs.xpt)...")
    try:
        # Direct read using pyreadstat (bypasses Pandas SAS issues)
        # read_xport returns a tuple: (DataFrame, Metadata)
        pdf, meta = pyreadstat.read_xport("data/vs.xpt")
        
        # Convert to Polars
        df = pl.from_pandas(pdf)
        print(f"   Input Rows: {len(df)}")
        
    except Exception as e:
        print(f"   ❌ Error loading xpt: {e}")
        return

    # 5. EXECUTE THE ENGINE
    print("\n🚀 Executing Semantic Graph...")
    transpiler = ActiveTranspiler()
    
    total_matched = 0
    
    for sub_def in vstestcd.value_level_metadata:
        # A. Compile Logic
        filter_expr = transpiler.compile_filter(sub_def.where_clause)
        
        # B. Apply Filter
        try:
            subset = df.filter(filter_expr)
            count = len(subset)
            total_matched += count
            
            # C. Get the Logic text
            if sub_def.where_clause:
                check = sub_def.where_clause[0]
                # Clean value presentation
                val_display = str(check.values[0]).replace("b'", "").replace("'", "")
                logic_str = f"{check.variable_oid} == '{val_display}'"
            else:
                logic_str = "Global"

            # D. Print Report (Only non-empty)
            if count > 0:
                print(f"   🔹 {sub_def.name:<10} | Rule: [{logic_str:<25}] | Rows: {count}")
                
                # E. Stat Check
                if "VSSTRESN" in subset.columns:
                    # Filter out nulls for mean calculation
                    valid_vals = subset.select(pl.col("VSSTRESN")).drop_nulls()
                    if len(valid_vals) > 0:
                        mean_val = valid_vals["VSSTRESN"].mean()
                        print(f"      └── Data Profile: Mean = {mean_val:.2f}")
        except Exception as filter_err:
            print(f"   ⚠️ Could not filter {sub_def.name}: {filter_err}")

    print("-" * 60)
    print(f"🏁 Engine Complete. Processed {total_matched} defined records.")
    
    unmatched = len(df) - total_matched
    if unmatched > 0:
        print(f"⚠️  DRIFT DETECTED: {unmatched} rows in the dataset matched NO definition.")

if __name__ == "__main__":
    main()