from __future__ import annotations

import sqlite3
import streamlit as st

from app.shared import DB_PATH, get_database_stats


def display_database_overview():
    st.markdown('<h1 class="main-header">🧬 血浆cfRNA溯源数据库</h1>', unsafe_allow_html=True)
    st.markdown("""
    <div class="info-box">
    <strong>系统简介</strong>：本系统基于猕猴全脑转录组图谱，提供血浆cfRNA数据的组织溯源分析功能。
    通过多种算法（相关性分析、矩阵分解、标记基因分析）综合推断cfRNA的可能来源脑区。
    </div>
    """, unsafe_allow_html=True)

    conn = sqlite3.connect(DB_PATH)
    stats = get_database_stats(conn)
    conn.close()

    col1, col2, col3, col4 = st.columns(4)
    with col1:
        st.metric("参考脑区", f"{stats.get('macaque_brain_atlas', 0)}")
    with col2:
        st.metric("参考基因", f"{stats.get('reference_expression', 0):,}")
    with col3:
        st.metric("cfRNA样本", f"{stats.get('cfrna_samples', 0)}")
    with col4:
        st.metric("溯源分析", f"{stats.get('source_tracing_results', 0)}")

    st.markdown('<h2 class="sub-header">工作流程</h2>', unsafe_allow_html=True)
    col1, col2, col3 = st.columns(3)
    with col1:
        st.info("""
        **📥 数据上传**

        1. 上传cfRNA表达数据
        2. 填写样本元数据
        3. 质量控制检查
        """)
    with col2:
        st.warning("""
        **🔬 溯源分析**

        1. 选择分析算法
        2. 执行溯源计算
        3. 查看分析结果
        """)
    with col3:
        st.success("""
        **📊 结果解读**

        1. 查看源区域排名
        2. 检查置信度
        3. 导出分析报告
        """)
