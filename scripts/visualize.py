import sys
import os

# Add project root to python path to allow importing 'src'
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from src.active_define.parser import DefineXMLParser

def generate_mermaid(domain_name: str, study):
    # (Copy the generate_mermaid function logic from before)
    domain = next((d for d in study.domains if d.name == domain_name), None)
    if not domain: return "Domain not found"
    
    lines = ["graph LR"]
    lines.append("    classDef root fill:#f96,stroke:#333,stroke-width:2px,color:black;")
    lines.append("    classDef var fill:#bbf,stroke:#333,color:black;")
    lines.append("    classDef logic fill:#dff,stroke:#333,stroke-dasharray: 5 5,color:black;")
    
    root_id = f"DOM_{domain.name}"
    lines.append(f"    {root_id}[{domain.name} Domain]:::root")

    for item in domain.items:
        if item.value_level_metadata:
            parent_id = f"VAR_{item.name}"
            lines.append(f"    {root_id} --> {parent_id}({item.name}):::var")
            for i, case in enumerate(item.value_level_metadata[:6]):
                child_id = f"CASE_{item.name}_{i}"
                if case.where_clause:
                    check = case.where_clause[0]
                    val_str = str(check.values[0]).replace("'", "")
                    logic_text = f"If {check.operator} {val_str}"
                else:
                    logic_text = "Default"
                lines.append(f"    {parent_id} -->|{logic_text}| {child_id}[{case.name}]:::logic")
    return "\n".join(lines)

def main():
    xml_path = "data/define.xml"
    parser = DefineXMLParser(xml_path)
    study = parser.parse()
    print(generate_mermaid("VS", study))

if __name__ == "__main__":
    main()