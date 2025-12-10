from typing import List, Optional
from pydantic import BaseModel, Field

class WhereClauseCheck(BaseModel):
    variable_oid: str
    operator: str
    values: List[str]

class CodelistTerm(BaseModel):
    submission_value: str
    decode_value: Optional[str] = None

class ItemDef(BaseModel):
    oid: str
    name: str
    label: str
    datatype: str
    length: Optional[int] = None
    codelist: Optional[List[CodelistTerm]] = None
    
    # Logic Constraints
    where_clause: Optional[List[WhereClauseCheck]] = None
    
    # If this variable has Value Level Metadata, we store the sub-definitions here
    value_level_metadata: List['ItemDef'] = Field(default_factory=list)

class DomainMetadata(BaseModel):
    name: str
    description: str
    items: List[ItemDef] = Field(default_factory=list)

class StudyMetadata(BaseModel):
    protocol_name: str
    domains: List[DomainMetadata] = Field(default_factory=list)