from __future__ import annotations

import streamlit as st


def render_run_meta(meta: dict):
    eff_sigset = meta.get('sigset_id', None)
    st.caption(f"运行参数：atlas_id={meta.get('atlas_id')} | sigset_id={eff_sigset} | use_value={meta.get('use_value')} | bootstrap_n={meta.get('bootstrap_n')}")
    if eff_sigset is None:
        st.warning('当前分析未启用 signature（可能退回 marker/全基因模式，区分度更差）。')


def render_primary_metrics(results_rows, meta):
    m1, m2, m3 = st.columns(3)
    if results_rows:
        top_row = results_rows[0]
        m1.metric('最可能来源', f"{top_row.get('region_id')}", delta=f"score: {top_row.get('score',0.0):.3f}")
    else:
        m1.metric('最可能来源', '无法确定')
    m2.metric('总体置信度(softmax)', f"{(results_rows[0].get('confidence',0.0) if results_rows else 0.0):.3f}")
    m3.metric('使用基因数', f"{meta.get('n_genes',0)}")
