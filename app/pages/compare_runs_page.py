from __future__ import annotations

import pandas as pd
import plotly.express as px
import streamlit as st

from app.shared import DB_PATH
from data.dao import list_runs, get_run_results


def display_run_compare():
    st.markdown('<h2 class="sub-header">Run 对比</h2>', unsafe_allow_html=True)
    runs_df = list_runs(DB_PATH, limit=300)
    if runs_df.empty:
        st.info("未发现 analysis_runs 记录。请在溯源分析页面使用 v2 引擎运行一次分析后再来对比。")
        return
    sample_ids = ["(全部)"] + sorted(runs_df['sample_id'].astype(str).unique().tolist())
    filt = st.selectbox("按样本过滤", sample_ids, index=0)
    view_df = runs_df if filt == "(全部)" else runs_df[runs_df['sample_id'].astype(str) == filt]
    options = [f"{r.run_id} | sample:{r.sample_id} | {r.method} | {r.created_at}" for r in view_df.itertuples()]
    chosen = st.multiselect("选择要对比的Run（建议2-5个）", options, default=options[:2])
    if not chosen:
        return
    run_ids = [c.split(' | ')[0] for c in chosen]
    res_list = []
    for rid in run_ids:
        df = get_run_results(DB_PATH, rid)
        if df.empty:
            continue
        df = df.copy()
        df['run_id'] = rid
        res_list.append(df)
    if not res_list:
        st.warning("所选Run未找到结果（analysis_results为空）。")
        return
    res = pd.concat(res_list, ignore_index=True)
    topn = st.slider("对比TopN", 3, 30, 10)
    res_top = res[res['rank'] <= topn].copy()
    metric_choice = st.selectbox("对比指标", ["score", "fraction", "confidence"], index=0)
    if metric_choice not in res_top.columns:
        st.info(f"该指标 {metric_choice} 在结果中不存在，换一个试试。")
        return
    pivot = res_top.pivot_table(index='region_id', columns='run_id', values=metric_choice, aggfunc='first').fillna(0.0)
    st.markdown("#### 对比表")
    st.dataframe(pivot, use_container_width=True)
    st.markdown("#### 对比图")
    plot_df = pivot.reset_index().melt(id_vars=['region_id'], var_name='run_id', value_name=metric_choice)
    fig = px.bar(plot_df, x=metric_choice, y='region_id', color='run_id', orientation='h', barmode='group')
    fig.update_layout(height=min(900, 35 * (plot_df['region_id'].nunique() + 5)))
    st.plotly_chart(fig, use_container_width=True)
