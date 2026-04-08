from __future__ import annotations

import sqlite3
from typing import Optional

import pandas as pd
import plotly.express as px
import streamlit as st

from app.shared import DB_PATH


@st.cache_data(show_spinner=False)
def _load_table(query: str, params: tuple = ()) -> pd.DataFrame:
    conn = sqlite3.connect(DB_PATH)
    try:
        return pd.read_sql_query(query, conn, params=params)
    finally:
        conn.close()


@st.cache_data(show_spinner=False)
def _get_bo2023_table_names() -> list[str]:
    df = _load_table(
        """
        SELECT name
        FROM sqlite_master
        WHERE type='table' AND name LIKE 'bo2023_%'
        ORDER BY name
        """
    )
    return df["name"].tolist() if not df.empty else []


@st.cache_data(show_spinner=False)
def _get_bo2023_views() -> list[str]:
    df = _load_table(
        """
        SELECT name
        FROM sqlite_master
        WHERE type='view' AND name LIKE 'bo2023_%'
        ORDER BY name
        """
    )
    return df["name"].tolist() if not df.empty else []


@st.cache_data(show_spinner=False)
def _get_table_columns(table_name: str) -> list[str]:
    conn = sqlite3.connect(DB_PATH)
    try:
        cur = conn.cursor()
        cur.execute(f"PRAGMA table_info({table_name})")
        return [r[1] for r in cur.fetchall()]
    finally:
        conn.close()


@st.cache_data(show_spinner=False)
def _load_bo2023_regions() -> pd.DataFrame:
    return _load_table(
        """
        SELECT
            r.region,
            r.full_name,
            COALESCE(r.dictionary_lobe, c.lobe, r.lobe) AS lobe,
            r.regional_map,
            COALESCE(c.neocortexregion, r.neocortexregion) AS neocortexregion,
            c.total_sample_count,
            q.rin,
            q.uniquely_mapped_percent,
            q.pct_mrna_bases,
            q.pct_usable_bases,
            q.pct_correct_strand_reads
        FROM bo2023_regions r
        LEFT JOIN bo2023_region_sample_coverage c
            ON r.region = c.region
        LEFT JOIN bo2023_region_qc_overview q
            ON r.region = q.region
        ORDER BY r.region
        """
    )


@st.cache_data(show_spinner=False)
def _load_bo2023_qc() -> pd.DataFrame:
    return _load_table(
        """
        SELECT region, lobe, neocortexregion, rin, uniquely_mapped_percent,
               pct_pf_reads_aligned, pct_mrna_bases, pct_usable_bases,
               pct_correct_strand_reads, at_dropout, gc_dropout
        FROM bo2023_region_qc_overview
        ORDER BY region
        """
    )


@st.cache_data(show_spinner=False)
def _load_bo2023_deg_summary() -> pd.DataFrame:
    return _load_table(
        """
        SELECT type, region, number, lobe, percentage
        FROM bo2023_region_deg_summary
        ORDER BY number DESC
        """
    )


@st.cache_data(show_spinner=False)
def _load_bo2023_ct_catalog() -> pd.DataFrame:
    return _load_table(
        """
        SELECT gene_name, aggregate, age2, age3, age4, age5, age6, age7, age8
        FROM bo2023_ct_gene_catalog
        ORDER BY aggregate DESC
        """
    )


@st.cache_data(show_spinner=False)
def _search_ct_gene(keyword: str) -> pd.DataFrame:
    kw = f"%{keyword.strip()}%"
    return _load_table(
        """
        SELECT gene_name, aggregate, age2, age3, age4, age5, age6, age7, age8
        FROM bo2023_ct_gene_catalog
        WHERE gene_name LIKE ?
        ORDER BY aggregate DESC
        LIMIT 100
        """,
        (kw,),
    )


@st.cache_data(show_spinner=False)
def _search_module_gene(keyword: str) -> pd.DataFrame:
    kw = f"%{keyword.strip()}%"
    return _load_table(
        """
        SELECT gene_name, geneid, gene_type, m20, m4
        FROM bo2023_wgcna_cortical_expressed_genes_and_modules
        WHERE gene_name LIKE ? OR geneid LIKE ?
        ORDER BY gene_name
        LIMIT 200
        """,
        (kw, kw),
    )


@st.cache_data(show_spinner=False)
def _load_custom_table_preview(table_name: str, limit: int = 200) -> pd.DataFrame:
    safe_name = "".join(ch for ch in table_name if ch.isalnum() or ch == "_")
    if not safe_name.startswith("bo2023_"):
        raise ValueError("仅允许浏览 bo2023_ 表")
    return _load_table(f"SELECT * FROM {safe_name} LIMIT {int(limit)}")


@st.cache_data(show_spinner=False)
def _has_bo2023() -> bool:
    tables = _get_bo2023_table_names()
    return len(tables) > 0


def _display_legacy_atlas():
    st.markdown('<h3 class="sub-header">旧版参考图谱</h3>', unsafe_allow_html=True)
    regions_df = _load_table(
        """
        SELECT region_id, region_name, region_acronym, parent_region_id
        FROM macaque_brain_atlas
        ORDER BY region_id
        """
    )
    st.dataframe(regions_df, use_container_width=True)
    st.markdown('<h3 class="sub-header">基因表达查询</h3>', unsafe_allow_html=True)
    gene_input = st.text_input("输入基因符号", placeholder="例如: GAD1, SLC17A7", key="legacy_gene_input")
    if gene_input:
        gene_df = _load_table(
            """
            SELECT gene_symbol, gene_name, region_id, region_name, avg_tpm
            FROM reference_expression
            WHERE gene_symbol = ?
            ORDER BY avg_tpm DESC
            """,
            (gene_input,),
        )
        if len(gene_df) > 0:
            st.dataframe(gene_df, use_container_width=True)
            fig = px.bar(
                gene_df,
                x='region_id',
                y='avg_tpm',
                title=f"基因 {gene_input} 在各脑区的表达水平",
                color='avg_tpm',
                color_continuous_scale='Viridis'
            )
            fig.update_layout(height=400)
            st.plotly_chart(fig, use_container_width=True)
        else:
            st.warning(f"未找到基因 {gene_input} 的表达数据")


def _display_bo2023_browser():
    if not _has_bo2023():
        st.warning("当前数据库中未检测到 bo2023_* 表。")
        return

    st.markdown('<h3 class="sub-header">王征组 atlas 浏览器</h3>', unsafe_allow_html=True)
    st.markdown(
        """
        <div class="info-box">
        这里浏览的是 <strong>Bo 2023 / 王征组 bulk atlas 建库骨架与注释层</strong>，
        已接入当前 SQLite 库，可直接查看脑区注释、QC、取样覆盖、DEG 概览、CT 相关基因和模块注释。
        </div>
        """,
        unsafe_allow_html=True,
    )

    regions_df = _load_bo2023_regions()
    qc_df = _load_bo2023_qc()
    deg_df = _load_bo2023_deg_summary()
    ct_df = _load_bo2023_ct_catalog()

    col1, col2, col3, col4 = st.columns(4)
    col1.metric("脑区数", int(regions_df["region"].nunique()) if not regions_df.empty else 0)
    col2.metric("叶别数", int(regions_df["lobe"].nunique()) if not regions_df.empty else 0)
    col3.metric("CT 相关基因", int(ct_df["gene_name"].nunique()) if not ct_df.empty else 0)
    col4.metric("bo2023 表/视图", len(_get_bo2023_table_names()) + len(_get_bo2023_views()))

    tab1, tab2, tab3, tab4, tab5 = st.tabs([
        "脑区总览", "QC 与覆盖", "基因/模块查询", "富集与CT层", "全表浏览"
    ])

    with tab1:
        lobe_options = ["全部"] + sorted([x for x in regions_df["lobe"].dropna().unique().tolist() if str(x).strip()])
        map_options = ["全部"] + sorted([x for x in regions_df["regional_map"].dropna().unique().tolist() if str(x).strip()])
        col_a, col_b, col_c = st.columns([1, 1, 1])
        selected_lobe = col_a.selectbox("按叶别筛选", lobe_options, key="bo2023_lobe")
        selected_map = col_b.selectbox("按区域 map 筛选", map_options, key="bo2023_map")
        selected_neocortex = col_c.selectbox("Neocortex", ["全部", "Yes", "No"], key="bo2023_neocortex")

        filtered = regions_df.copy()
        if selected_lobe != "全部":
            filtered = filtered[filtered["lobe"] == selected_lobe]
        if selected_map != "全部":
            filtered = filtered[filtered["regional_map"] == selected_map]
        if selected_neocortex != "全部":
            filtered = filtered[filtered["neocortexregion"] == selected_neocortex]

        st.dataframe(filtered, use_container_width=True, hide_index=True)
        if not filtered.empty:
            fig = px.bar(
                filtered.sort_values("total_sample_count", ascending=False),
                x="region",
                y="total_sample_count",
                color="lobe",
                hover_data=["full_name", "regional_map", "rin"],
                title="各脑区取样覆盖"
            )
            fig.update_layout(height=500, xaxis_title="Region", yaxis_title="Total sample count")
            st.plotly_chart(fig, use_container_width=True)

            map_counts = filtered.groupby("regional_map", dropna=False)["region"].nunique().reset_index(name="n_regions")
            map_counts["regional_map"] = map_counts["regional_map"].fillna("NA")
            fig2 = px.bar(map_counts.sort_values("n_regions", ascending=False), x="regional_map", y="n_regions", title="Regional map 覆盖脑区数")
            fig2.update_layout(height=380)
            st.plotly_chart(fig2, use_container_width=True)

    with tab2:
        qc_lobes = ["全部"] + sorted([x for x in qc_df["lobe"].dropna().unique().tolist() if str(x).strip()])
        qc_lobe = st.selectbox("QC 叶别筛选", qc_lobes, key="bo2023_qc_lobe")
        qc_view = qc_df.copy()
        if qc_lobe != "全部":
            qc_view = qc_view[qc_view["lobe"] == qc_lobe]
        st.dataframe(qc_view, use_container_width=True, hide_index=True)

        metric_name = st.selectbox(
            "选择 QC 指标",
            ["rin", "uniquely_mapped_percent", "pct_pf_reads_aligned", "pct_mrna_bases", "pct_usable_bases", "pct_correct_strand_reads", "at_dropout", "gc_dropout"],
            key="bo2023_qc_metric",
        )
        fig = px.box(qc_view, x="lobe", y=metric_name, color="neocortexregion", points="all", title=f"{metric_name} 按叶别分布")
        fig.update_layout(height=500)
        st.plotly_chart(fig, use_container_width=True)

        coverage_df = _load_table("SELECT * FROM bo2023_region_sample_presence_matrix ORDER BY region")
        monkey_cols = [c for c in coverage_df.columns if c not in {"region", "roi173", "neocortexregion", "lobe", "total_sample_count"}]
        if monkey_cols:
            melt_df = coverage_df.melt(
                id_vars=[c for c in ["region", "lobe"] if c in coverage_df.columns],
                value_vars=monkey_cols,
                var_name="monkey_id",
                value_name="sample_count",
            )
            fig2 = px.density_heatmap(melt_df, x="monkey_id", y="region", z="sample_count", title="各猴 × 脑区取样热图")
            fig2.update_layout(height=1000)
            st.plotly_chart(fig2, use_container_width=True)

    with tab3:
        gene_keyword = st.text_input("搜索基因（CT gene / WGCNA gene）", placeholder="例如 FEZF2, GAD1, CRYM", key="bo2023_gene_kw")
        col_g1, col_g2 = st.columns(2)
        if gene_keyword:
            ct_hit = _search_ct_gene(gene_keyword)
            module_hit = _search_module_gene(gene_keyword)
            with col_g1:
                st.markdown("#### CT 相关基因命中")
                st.dataframe(ct_hit, use_container_width=True, hide_index=True)
                if not ct_hit.empty:
                    long_ct = ct_hit.melt(id_vars=["gene_name"], value_vars=[c for c in ct_hit.columns if c.startswith("age")], var_name="age", value_name="score")
                    fig = px.line(long_ct, x="age", y="score", color="gene_name", markers=True, title="CT 相关基因年龄轨迹")
                    fig.update_layout(height=420)
                    st.plotly_chart(fig, use_container_width=True)
            with col_g2:
                st.markdown("#### WGCNA / 模块命中")
                st.dataframe(module_hit, use_container_width=True, hide_index=True)
        else:
            st.info("输入基因名后，可同时查询 CT 相关基因表与 WGCNA 模块基因表。")

        st.markdown("#### 脑区 DEG 概览")
        deg_type = st.selectbox("DEG 类型", sorted(deg_df["type"].dropna().unique().tolist()), key="bo2023_deg_type")
        top_n = st.slider("显示 Top N 脑区", min_value=10, max_value=60, value=20, step=5, key="bo2023_deg_n")
        deg_view = deg_df[deg_df["type"] == deg_type].sort_values("number", ascending=False).head(top_n)
        st.dataframe(deg_view, use_container_width=True, hide_index=True)
        fig = px.bar(deg_view, x="region", y="number", color="lobe", hover_data=["percentage"], title=f"{deg_type} 脑区 DEG 数量 Top {top_n}")
        fig.update_layout(height=480)
        st.plotly_chart(fig, use_container_width=True)

    with tab4:
        st.markdown("#### CT 相关基因目录")
        st.dataframe(ct_df.head(200), use_container_width=True, hide_index=True)

        col_e1, col_e2 = st.columns(2)
        with col_e1:
            go_df = _load_table("SELECT * FROM bo2023_ct_genes_go_enrichment LIMIT 200")
            st.markdown("#### GO 富集前 200 行")
            st.dataframe(go_df, use_container_width=True, hide_index=True)
        with col_e2:
            panel_df = _load_table("SELECT * FROM bo2023_ct_gene_panel_overlap LIMIT 200")
            st.markdown("#### CT gene panel overlap 前 200 行")
            st.dataframe(panel_df, use_container_width=True, hide_index=True)

        enrich_tables = {
            "V1 major": "bo2023_v1_major_celltype_enrichment",
            "CTX Han major": "bo2023_ctx_han_major_celltype_enrichment",
            "dlPFC major": "bo2023_dlpfc_major_celltype_enrichment",
            "V1 subtype": "bo2023_v1_cell_subtype_enrichment",
            "CTX Han subtype": "bo2023_ctx_han_cell_subtype_enrichment",
            "dlPFC subtype": "bo2023_dlpfc_cell_subtype_enrichment",
        }
        selected_enrich = st.selectbox("细胞类型富集表", list(enrich_tables.keys()), key="bo2023_enrich_table")
        enrich_df = _load_table(f"SELECT * FROM {enrich_tables[selected_enrich]} LIMIT 300")
        st.dataframe(enrich_df, use_container_width=True, hide_index=True)

    with tab5:
        all_sources = _get_bo2023_views() + _get_bo2023_table_names()
        selected_table = st.selectbox("选择 bo2023_* 表或视图", all_sources, key="bo2023_custom_table")
        preview_limit = st.slider("预览行数", 20, 500, 100, 20, key="bo2023_preview_limit")
        preview_df = _load_custom_table_preview(selected_table, preview_limit)
        st.caption(f"字段: {', '.join(_get_table_columns(selected_table))}")
        st.dataframe(preview_df, use_container_width=True, hide_index=True)
        csv_bytes = preview_df.to_csv(index=False).encode("utf-8-sig")
        st.download_button("下载当前预览 CSV", csv_bytes, file_name=f"{selected_table}_preview.csv", mime="text/csv")


def display_atlas_browser():
    st.markdown('<h2 class="sub-header">猕猴参考图谱浏览器</h2>', unsafe_allow_html=True)
    tab_legacy, tab_bo2023 = st.tabs(["旧版图谱", "王征组 atlas 浏览器"])
    with tab_legacy:
        _display_legacy_atlas()
    with tab_bo2023:
        _display_bo2023_browser()
