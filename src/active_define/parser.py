from lxml import etree
from typing import Dict, List
from src.active_define.models import (
    StudyMetadata, DomainMetadata, ItemDef, WhereClauseCheck, CodelistTerm
)

class DefineXMLParser:
    def __init__(self, xml_path: str):
        self.xml_path = xml_path
        self.tree = etree.parse(xml_path)
        self.root = self.tree.getroot()
        self.ns = {k: v for k, v in self.root.nsmap.items() if k}
        if None in self.root.nsmap:
            self.ns['odm'] = self.root.nsmap[None]
        
        # Explicitly ensure 'def' namespace exists for lxml searching
        if 'def' not in self.ns:
             self.ns['def'] = "http://www.cdisc.org/ns/def/v1.0"

    def parse(self) -> StudyMetadata:
        # 1. Header Info
        protocol_name = self.root.find(".//odm:Study/odm:GlobalVariables/odm:ProtocolName", self.ns).text
        
        # 2. Pre-load Lookups
        self._codelists = self._map_codelists()
        self._where_clauses = self._map_where_clauses()
        self._items = self._map_item_defs() 

        # 3. Parse Domains
        domains = []
        for ig in self.root.findall(".//odm:ItemGroupDef", self.ns):
            # Skip Value Lists (they are parsed recursively)
            if ig.get("Role") == "Value List" or ig.get("Name", "").startswith("ValueList"):
                continue
            domains.append(self._parse_domain(ig))

        return StudyMetadata(protocol_name=protocol_name, domains=domains)

    def _parse_domain(self, element: etree.Element) -> DomainMetadata:
        name = element.get("Name")
        desc_el = element.find("./odm:Description/odm:TranslatedText", self.ns)
        description = desc_el.text if desc_el is not None else name
        
        items = []
        for item_ref in element.findall("./odm:ItemRef", self.ns):
            item_oid = item_ref.get("ItemOID")
            
            if item_oid in self._items:
                base_item = self._items[item_oid]
                
                # Check actual ItemDef node for ValueListRef
                item_def_node = self.root.find(f".//odm:ItemDef[@OID='{item_oid}']", self.ns)
                
                if item_def_node is not None:
                    vlm = self._parse_vlm_for_item(item_def_node)
                    if vlm:
                        base_item = base_item.model_copy(update={"value_level_metadata": vlm})
                
                items.append(base_item)

        return DomainMetadata(name=name, description=description, items=items)

    def _parse_vlm_for_item(self, item_def_node: etree.Element) -> List[ItemDef]:
        """Checks for ValueListRef and parses children if found."""
        vl_ref = item_def_node.find("./def:ValueListRef", self.ns)
        
        if vl_ref is None:
            return []
            
        vl_oid = vl_ref.get("ValueListOID")
        
        # Find the ValueList definition
        vl_group = self.root.find(f".//odm:ItemGroupDef[@OID='{vl_oid}']", self.ns)
        if vl_group is None:
             vl_group = self.root.find(f".//def:ValueListDef[@OID='{vl_oid}']", self.ns)

        if vl_group is None:
            return []
            
        vlm_items = []
        for item_ref in vl_group.findall("./odm:ItemRef", self.ns):
            item_oid = item_ref.get("ItemOID")
            
            # 1. Try to find explicit logic (Modern Define-XML)
            wc_refs = item_ref.findall("./odm:WhereClauseRef", self.ns)
            checks = []
            for wc in wc_refs:
                wc_oid = wc.get("WhereClauseOID")
                if wc_oid in self._where_clauses:
                    checks.extend(self._where_clauses[wc_oid])
            
            # 2. Smart Inference (Legacy Define-XML 1.0 Polyfill)
            # If no logic is found, and the ItemOID looks like "Domain.Var.Value"
            # (e.g. "VS.VSTESTCD.DIABP"), we infer: VSTESTCD == DIABP
            if not checks and "." in item_oid:
                parts = item_oid.split(".")
                # Heuristic: The last part is likely the value (DIABP)
                # The second to last part is the Variable (VSTESTCD)
                if len(parts) >= 3:
                    inferred_val = parts[-1]
                    inferred_var = parts[-2]
                    
                    # Create a synthetic check
                    checks.append(WhereClauseCheck(
                        variable_oid=inferred_var,
                        operator="EQ",
                        values=[inferred_val]
                    ))

            # Recursive lookup
            if item_oid in self._items:
                vlm_obj = self._items[item_oid].model_copy(update={"where_clause": checks})
                vlm_items.append(vlm_obj)

        return vlm_items

    def _map_item_defs(self) -> Dict[str, ItemDef]:
        mapping = {}
        for item in self.root.findall(".//odm:ItemDef", self.ns):
            oid = item.get("OID")
            name = item.get("Name")
            datatype = item.get("DataType")
            
            label_node = item.find("./odm:Description/odm:TranslatedText", self.ns)
            label = label_node.text if label_node is not None else name
            
            # Codelist
            cl_ref = item.find("./odm:CodeListRef", self.ns)
            cl_items = None
            if cl_ref is not None:
                cl_oid = cl_ref.get("CodeListOID")
                cl_items = self._codelists.get(cl_oid)

            mapping[oid] = ItemDef(
                oid=oid, name=name, label=label, datatype=datatype, codelist=cl_items
            )
        return mapping

    def _map_codelists(self) -> Dict[str, List[CodelistTerm]]:
        mapping = {}
        for cl in self.root.findall(".//odm:CodeList", self.ns):
            oid = cl.get("OID")
            terms = []
            for item in cl.findall("./odm:CodeListItem", self.ns):
                val = item.get("CodedValue")
                decode_el = item.find("./odm:Decode/odm:TranslatedText", self.ns)
                decode = decode_el.text if decode_el is not None else None
                terms.append(CodelistTerm(submission_value=val, decode_value=decode))
            mapping[oid] = terms
        return mapping

    def _map_where_clauses(self) -> Dict[str, List[WhereClauseCheck]]:
        mapping = {}
        # Try both locations for WhereClauseDef (Standard vs Define 1.0)
        wc_nodes = self.root.findall(".//def:WhereClauseDef", self.ns)
        
        for wc in wc_nodes:
            oid = wc.get("OID")
            checks = []
            for rc in wc.findall("./def:RangeCheck", self.ns):
                comparator = rc.get("Comparator")
                item_ref = rc.find("./def:ItemRef", self.ns)
                item_oid = item_ref.get("ItemOID") if item_ref is not None else "Unknown"
                
                values = [v.text for v in rc.findall("./def:CheckValue", self.ns)]
                checks.append(WhereClauseCheck(variable_oid=item_oid, operator=comparator, values=values))
            mapping[oid] = checks
        return mapping