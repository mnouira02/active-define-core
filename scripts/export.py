import sys
import os
import json

# Add project root to python path to allow importing 'src'
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from src.active_define.parser import DefineXMLParser

def main():
    # Use path relative to the project root (assuming script runs from root)
    xml_path = "data/define.xml"
    
    print(f"📦 Exporting Schema from {xml_path}...")
    parser = DefineXMLParser(xml_path)
    study = parser.parse()
    
    study_dict = study.model_dump()
    output_file = "compiled_metadata.json"
    
    with open(output_file, "w") as f:
        json.dump(study_dict, f, indent=2)
        
    print(f"✅ Success! Artifact saved to: {output_file}")

if __name__ == "__main__":
    main()