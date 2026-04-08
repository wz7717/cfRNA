from __future__ import annotations

import streamlit as st

from app.shared import DB_PATH, init_database, inject_global_style
from data.dao import get_system_metrics
from app.pages.overview_page import display_database_overview
from app.pages.upload_page import display_data_upload
from app.pages.sample_manage_page import display_sample_list
from app.pages.tracing_page import display_source_tracing
from app.pages.atlas_page import display_atlas_browser
from app.pages.compare_runs_page import display_run_compare
from app.pages.benchmark_page import display_benchmark_page


PAGES = {
    "📊 数据库概览": display_database_overview,
    "📥 数据上传": display_data_upload,
    "📋 样本管理": display_sample_list,
    "🔬 溯源分析": display_source_tracing,
    "🗺️ 参考图谱": display_atlas_browser,
    "🆚 Run对比": display_run_compare,
    "📈 Benchmark": display_benchmark_page,
}


def main():
    st.set_page_config(page_title="血浆cfRNA溯源数据库", page_icon="🧬", layout="wide", initial_sidebar_state="expanded")
    inject_global_style()
    init_database()

    with st.sidebar:
        st.title("🧬 cfRNA溯源数据库")
        st.markdown("---")

        page_names = list(PAGES.keys())

        if "page" not in st.session_state or st.session_state.page not in page_names:
            st.session_state.page = page_names[0]
        st.radio(
            "选择功能",
            page_names,
            key="page"
        )

        st.markdown("---")
        st.markdown("### 系统信息")
        metrics = get_system_metrics(DB_PATH)
        st.metric("样本数", metrics.get("n_samples", 0))
        st.metric("分析数", metrics.get("n_analyses", 0))
        st.markdown("---")
        st.info("""
        **使用说明**:
        1. 上传cfRNA数据
        2. 执行溯源分析
        3. 查看结果和报告
        """)
    
    page = st.session_state.page
    PAGES[page]()


if __name__ == "__main__":
    main()
