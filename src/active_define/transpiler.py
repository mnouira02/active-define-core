"""
transpiler.py
The 'Execution Engine'.
Converts Semantic Graph objects (WhereClauses) into Polars Expressions.
"""
import polars as pl
from typing import List, Optional
from src.active_define.models import WhereClauseCheck

class ActiveTranspiler:
    """
    Compiles abstract metadata constraints into executable code.
    """
    
    @staticmethod
    def compile_filter(checks: List[WhereClauseCheck]) -> pl.Expr:
        """
        Turns a list of WhereClause checks into a single Polars Expression.
        Example:
          Input:  Check(var='LBTESTCD', op='EQ', val=['HGB'])
          Output: pl.col("LBTESTCD") == "HGB"
        """
        if not checks:
            return pl.lit(True) # Return "All Data" if no filter

        # Start with a "True" expression
        combined_expr = pl.lit(True)

        for check in checks:
            # Note: In real define.xml, ItemOID might be "IT.LB.LBTESTCD"
            # We strip the prefix to guess the column name (Simplified for MVP)
            # A robust production app uses the ItemDef to resolve this.
            col_name = check.variable_oid.split(".")[-1] 
            
            # Create the basic expression
            col = pl.col(col_name)
            
            current_expr = None
            
            # Handle Operators
            if check.operator == "EQ":
                # Handle single value vs list
                if len(check.values) == 1:
                    current_expr = (col == check.values[0])
                else:
                    current_expr = (col.is_in(check.values))
            
            elif check.operator == "IN":
                current_expr = (col.is_in(check.values))
            
            elif check.operator == "NOTIN":
                 current_expr = (~col.is_in(check.values))

            # Combine with AND logic
            if current_expr is not None:
                combined_expr = combined_expr & current_expr
        
        return combined_expr

    @staticmethod
    def validate_codelist(df: pl.DataFrame, col_name: str, valid_values: List[str]) -> pl.DataFrame:
        """
        Returns rows that VIOLATE the codelist.
        """
        if col_name not in df.columns:
            return pl.DataFrame() # Column missing, can't check
            
        # Filter for rows where column is NOT null AND NOT in valid_values
        drift = df.filter(
            (pl.col(col_name).is_not_null()) &
            (~pl.col(col_name).is_in(valid_values))
        )
        return drift