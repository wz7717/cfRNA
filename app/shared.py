from __future__ import annotations

from pathlib import Path
from typing import Dict
import sqlite3
import streamlit as st
from database_init import CSFRNASourceDatabase
from source_tracing import CSFRNASourceTracer
from data_processor import DataProcessor
from data.migrations import run_migrations
from data.bo2023_buildkit import import_buildkit_dir

DB_PATH = 'cfrna_source_tracing.db'
GLOBAL_STYLE = """
<style>
.main-header { font-size: 2.5rem; color: #2c3e50; text-align: center; margin-bottom: 1rem; }
.sub-header { font-size: 1.5rem; color: #34495e; margin-top: 1.5rem; margin-bottom: 0.8rem; border-bottom: 2px solid #3498db; padding-bottom: 0.3rem; }
.metric-card { background: linear-gradient(135deg, #667eea 0%, #764ba2 100%); border-radius: 15px; padding: 1.5rem; color: white; text-align: center; box-shadow: 0 4px 6px rgba(0,0,0,0.1); }
.info-box { background-color: #e8f4f8; border-left: 4px solid #3498db; padding: 1rem; border-radius: 5px; margin: 0.5rem 0; }
.success-box { background-color: #d4edda; border-left: 4px solid #28a745; padding: 1rem; border-radius: 5px; margin: 0.5rem 0; }
.warning-box { background-color: #fff3cd; border-left: 4px solid #ffc107; padding: 1rem; border-radius: 5px; margin: 0.5rem 0; }
</style>
"""

def inject_global_style() -> None: st.markdown(GLOBAL_STYLE, unsafe_allow_html=True)
@st.cache_resource
def init_database() -> str:
    db = CSFRNASourceDatabase(DB_PATH)
    if not Path(DB_PATH).exists(): db.initialize_database(); db.close()
    else: db.connect(); db.create_database_schema(); db.close()
    run_migrations(DB_PATH)
    buildkit_dir = Path(__file__).resolve().parents[1] / "bo2023_bulk_atlas_buildkit"
    try:
        if buildkit_dir.exists():
            conn = sqlite3.connect(DB_PATH)
            try:
                cur = conn.cursor()
                cur.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='bo2023_buildkit_catalog'")
                has_catalog = cur.fetchone() is not None
            finally:
                conn.close()
            if not has_catalog:
                import_buildkit_dir(DB_PATH, buildkit_dir)
    except Exception:
        pass
    return DB_PATH
@st.cache_resource
def init_tracer() -> CSFRNASourceTracer:
    init_database(); tracer = CSFRNASourceTracer(DB_PATH); tracer.load_reference_data(); return tracer
@st.cache_resource
def init_processor() -> DataProcessor:
    init_database(); return DataProcessor(DB_PATH)

def get_database_stats(conn: sqlite3.Connection) -> Dict:
    stats = {}; cursor = conn.cursor();
    for table in ['macaque_brain_atlas', 'reference_expression', 'cfrna_samples', 'cfrna_expression', 'source_tracing_results', 'region_gene_signature']:
        cursor.execute(f"SELECT COUNT(*) FROM {table}"); stats[table] = cursor.fetchone()[0]
    return stats
