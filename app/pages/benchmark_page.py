from __future__ import annotations

import io
import json as _json
from typing import Dict

import numpy as np
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from app.shared import DB_PATH


def _download_df_button(df: pd.DataFrame, label: str, filename: str):
    if df is None or df.empty:
        return
    buf = io.BytesIO()
    df.to_csv(buf, index=True if isinstance(df.index, pd.Index) and df.index.name is not None else False, encoding="utf-8-sig")
    buf.seek(0)
    st.download_button(label, buf.getvalue(), filename, "text/csv")


def _plot_confusion_heatmap(conf_df: pd.DataFrame, title: str):
    if conf_df is None or conf_df.empty:
        st.info("暂无可绘制的混淆矩阵。")
        return
    fig = px.imshow(
        conf_df,
        text_auto='.2f' if np.issubdtype(conf_df.to_numpy().dtype, np.floating) else True,
        aspect='auto',
        labels=dict(x='Predicted region', y='True region', color='Value'),
        title=title,
    )
    fig.update_layout(height=600)
    st.plotly_chart(fig, use_container_width=True)


def _plot_roc_curves(roc_curve_df: pd.DataFrame, roc_summary_df: pd.DataFrame):
    if roc_curve_df is None or roc_curve_df.empty:
        st.info("ROC 曲线需要至少两个类别且每类都存在正负样本。")
        return
    fig = px.line(
        roc_curve_df,
        x='fpr', y='tpr', color='region_id',
        title='One-vs-rest ROC curves',
        labels={'fpr': 'False positive rate', 'tpr': 'True positive rate', 'region_id': 'Region'},
    )
    fig.add_shape(type='line', x0=0, y0=0, x1=1, y1=1, line=dict(dash='dash'))
    if roc_summary_df is not None and not roc_summary_df.empty:
        for _, r in roc_summary_df.iterrows():
            auc_val = r.get('auc')
            if auc_val is not None and not pd.isna(auc_val):
                fig.add_annotation(x=0.98, y=max(0.02, 0.98 - 0.04 * _), xref='paper', yref='paper',
                                   text=f"{r['region_id']}: AUC={float(auc_val):.3f}", showarrow=False, align='right')
    fig.update_layout(height=620)
    st.plotly_chart(fig, use_container_width=True)


def _plot_separability(separability_df: pd.DataFrame):
    if separability_df is None or separability_df.empty:
        st.info("可分离性图需要至少两个有效样本和两个可比较脑区。")
        return
    pc1_var = float(separability_df['pc1_var'].iloc[0]) if 'pc1_var' in separability_df.columns else float('nan')
    pc2_var = float(separability_df['pc2_var'].iloc[0]) if 'pc2_var' in separability_df.columns else float('nan')
    fig = px.scatter(
        separability_df,
        x='pc1', y='pc2', color='label', symbol='hit1' if 'hit1' in separability_df.columns else None,
        hover_data=[c for c in ['sample_id', 'label', 'pred_top1', 'top1_confidence', 'top1_stability', 'decision_margin'] if c in separability_df.columns],
        title='Brain region separability in prediction space',
        labels={
            'pc1': f'PC1 ({pc1_var:.1%})' if np.isfinite(pc1_var) else 'PC1',
            'pc2': f'PC2 ({pc2_var:.1%})' if np.isfinite(pc2_var) else 'PC2',
            'label': 'True region',
        },
    )
    fig.update_layout(height=620)
    st.plotly_chart(fig, use_container_width=True)


def _plot_stability(detail_df: pd.DataFrame, stability_bin_df: pd.DataFrame):
    if detail_df is None or detail_df.empty:
        st.info("暂无稳定性数据。")
        return
    valid = detail_df[detail_df['abstained'] == 0].copy() if 'abstained' in detail_df.columns else detail_df.copy()
    if valid.empty:
        st.info("暂无有效的非弃权样本可用于稳定性分析。")
        return
    if 'top1_stability' not in valid.columns or valid['top1_stability'].isna().all():
        st.info("当前运行未产生 bootstrap 稳定性结果，请将 bootstrap_n 设为大于 0。")
        return
    fig = px.scatter(
        valid,
        x='top1_stability', y='top1_confidence', color='label', symbol='hit1',
        size='decision_margin' if 'decision_margin' in valid.columns else None,
        hover_data=[c for c in ['sample_id', 'pred_top1', 'pred_top2', 'decision_margin', 'overlap_genes'] if c in valid.columns],
        title='Stability vs confidence',
        labels={'top1_stability': 'Top1 stability', 'top1_confidence': 'Top1 confidence', 'label': 'True region'},
    )
    fig.update_layout(height=620)
    st.plotly_chart(fig, use_container_width=True)
    if stability_bin_df is not None and not stability_bin_df.empty:
        fig2 = px.bar(stability_bin_df, x='stability_bin', y='top1_acc', text='n_samples', title='Accuracy by stability bin', labels={'top1_acc': 'Top1 accuracy', 'stability_bin': 'Stability bin'})
        fig2.update_layout(yaxis=dict(range=[0, 1]), height=420)
        st.plotly_chart(fig2, use_container_width=True)


def display_benchmark_page():
    st.markdown('<h2 class="sub-header">Benchmark</h2>', unsafe_allow_html=True)
    st.markdown("""
    <div class="info-box">
    <strong>说明</strong>：Benchmark 默认从 <code>cfrna_samples.metadata</code>（JSON）中寻找标签字段（如 <code>ground_truth_region</code>）。
    若你的标签字段不同，可在下方输入自定义 key。默认会跳过混合标签，并对 overlap 太低的样本执行 abstain。
    这一版会额外生成：<strong>confusion matrix、ROC 曲线、脑区可分离性图、稳定性分析</strong>。
    </div>
    """, unsafe_allow_html=True)
    method = st.selectbox("评估方法", ["ensemble", "correlation", "nnls_simplex"], index=0)
    k = st.slider("Top-K", 1, 10, 3)
    limit = st.number_input("最多评估样本数（0表示不限制）", min_value=0, value=0, step=10)
    label_key = st.text_input("自定义标签字段key（可选）", value="")
    st.markdown("---")
    with st.expander("⚙️ 发表级Benchmark设置（推荐）", expanded=True):
        colA, colB, colC = st.columns(3)
        atlas_id = colA.number_input("atlas_id", min_value=1, value=1, step=1)
        sigset_id_in = colB.text_input("sigset_id（留空=自动最新）", value="")
        use_value = colC.selectbox("use_value", ["log1p", "tpm", "zscore"], index=0)
        colD, colE, colF = st.columns(3)
        l2 = colD.number_input("L2 正则 (l2)", min_value=0.0, value=1e-4, step=1e-4, format="%.6f")
        bootstrap_n = colE.number_input("bootstrap_n（稳定性分层用）", min_value=0, value=50, step=10)
        bootstrap_gene_frac = colF.slider("bootstrap_gene_frac", 0.1, 1.0, 0.7)
        ensemble_alpha = st.slider("ensemble_alpha（corr权重）", 0.0, 1.0, 0.5) if method == "ensemble" else 0.5
    with st.expander("🧠 自动调参 / 自动选择权重（ensemble）", expanded=False):
        st.markdown("用于在带标签样本上自动搜索最优 ensemble_alpha（可选 l2），并输出可发表指标表。")
        do_tune = st.checkbox("启用自动选择权重", value=(method == "ensemble"))
        optimize_metric = st.selectbox("优化目标", ["top1_acc", "auc"], index=0)
        alpha_step = st.selectbox("alpha步长", [0.05, 0.1, 0.2], index=1)
        tune_l2 = st.checkbox("同时搜索 l2", value=False)
    if 'benchmark_suite_cache' not in st.session_state:
        st.session_state['benchmark_suite_cache'] = None
    if 'benchmark_suite_meta' not in st.session_state:
        st.session_state['benchmark_suite_meta'] = None
    if st.button("📈 运行发表级Benchmark", type="primary"):
        with st.spinner("正在计算Benchmark..."):
            try:
                from benchmark_runner import run_paper_grade_benchmark_suite, auto_tune_ensemble_weights, default_label_extractor
                if label_key.strip():
                    def extractor(row: Dict):
                        meta = row.get('metadata')
                        if not meta:
                            return None
                        try:
                            obj = _json.loads(meta)
                        except Exception:
                            return None
                        return obj.get(label_key.strip())
                else:
                    extractor = default_label_extractor
                sigset_id = int(sigset_id_in) if sigset_id_in.strip() else None
                eff_l2 = float(l2)
                eff_alpha = float(ensemble_alpha)
                grid_df = None
                best_params = None
                if method == "ensemble" and do_tune:
                    step = float(alpha_step)
                    alpha_grid = [round(x, 4) for x in list(np.arange(0.0, 1.0 + 1e-9, step))]
                    l2_grid = [eff_l2] if not tune_l2 else [0.0, 1e-4, 1e-3, 1e-2]
                    best_params, grid_df = auto_tune_ensemble_weights(
                        db_path=DB_PATH,
                        atlas_id=int(atlas_id),
                        sigset_id=sigset_id,
                        use_value=use_value,
                        l2_grid=l2_grid,
                        alpha_grid=alpha_grid,
                        label_extractor=extractor,
                        limit=(None if int(limit) == 0 else int(limit)),
                        optimize_metric=optimize_metric,
                    )
                    if best_params and "ensemble_alpha" in best_params:
                        eff_alpha = float(best_params["ensemble_alpha"])
                        eff_l2 = float(best_params.get("l2", eff_l2))
                suite = run_paper_grade_benchmark_suite(
                    db_path=DB_PATH,
                    method=method,
                    k=int(k),
                    atlas_id=int(atlas_id),
                    sigset_id=sigset_id,
                    use_value=use_value,
                    l2=eff_l2,
                    ensemble_alpha=eff_alpha,
                    bootstrap_n=int(bootstrap_n),
                    bootstrap_gene_frac=float(bootstrap_gene_frac),
                    label_extractor=extractor,
                    limit=(None if int(limit) == 0 else int(limit)),
                )
                st.session_state['benchmark_suite_cache'] = suite
                st.session_state['benchmark_suite_meta'] = {
                    'method': method, 'k': int(k), 'atlas_id': int(atlas_id), 'sigset_id': sigset_id,
                    'use_value': use_value, 'l2': eff_l2, 'ensemble_alpha': (eff_alpha if method == 'ensemble' else None),
                    'bootstrap_n': int(bootstrap_n), 'bootstrap_gene_frac': float(bootstrap_gene_frac),
                    'limit': (None if int(limit) == 0 else int(limit)),
                }
                detail_df = suite['detail_df']
                metrics_df = suite['metrics_df']
                if detail_df.empty or metrics_df.empty:
                    st.warning("未找到可评估样本：请确保 cfrna_samples.metadata 中包含标签字段。")
                    return
                st.markdown("### ✅ 发表级指标表")
                st.dataframe(metrics_df.replace({np.nan: None}), use_container_width=True)
                st.markdown("### 🔧 实际使用参数")
                st.code({
                    "method": method, "atlas_id": int(atlas_id), "sigset_id": sigset_id,
                    "use_value": use_value, "l2": eff_l2,
                    "ensemble_alpha": (eff_alpha if method == "ensemble" else None),
                    "bootstrap_n": int(bootstrap_n), "bootstrap_gene_frac": float(bootstrap_gene_frac),
                }, language="python")
                if best_params is not None and "error" not in best_params:
                    st.success(f"自动选择结果：alpha={eff_alpha:.3f}, l2={eff_l2:.1e}（优化 {best_params.get('optimize_metric')}）")
                if grid_df is not None and not grid_df.empty:
                    st.markdown("#### 自动搜索网格结果（Top 20）")
                    st.dataframe(grid_df.head(20).replace({np.nan: None}), use_container_width=True)

                summary = detail_df.attrs.get("summary", {})
                hit_df = pd.DataFrame({
                    "metric": ["Top1", f"Top{k}", "Balanced acc", "AUC"],
                    "value": [
                        summary.get("top1_acc", 0) or 0,
                        summary.get(f"top{k}_acc", 0) or 0,
                        summary.get("balanced_acc", 0) or 0,
                        summary.get("auc", 0) or 0,
                    ]
                })
                fig = px.bar(hit_df, x="metric", y="value", title="Publish-grade summary metrics")
                fig.update_layout(yaxis=dict(range=[0, 1]), height=420)
                st.plotly_chart(fig, use_container_width=True)

                st.markdown("### 🧭 Confusion matrix")
                tab1, tab2 = st.tabs(["归一化热图", "原始计数热图"])
                with tab1:
                    _plot_confusion_heatmap(suite['confusion_norm_df'], 'Row-normalized confusion matrix')
                with tab2:
                    _plot_confusion_heatmap(suite['confusion_raw_df'], 'Raw-count confusion matrix')

                st.markdown("### 📉 ROC curves")
                _plot_roc_curves(suite['roc_curve_df'], suite['roc_summary_df'])
                if suite['roc_summary_df'] is not None and not suite['roc_summary_df'].empty:
                    st.dataframe(suite['roc_summary_df'].replace({np.nan: None}), use_container_width=True)

                st.markdown("### 🧠 Brain region separability")
                _plot_separability(suite['separability_df'])
                if suite['centroid_distance_df'] is not None and not suite['centroid_distance_df'].empty:
                    dist_pivot = suite['centroid_distance_df'].pivot(index='region_a', columns='region_b', values='centroid_distance')
                    _plot_confusion_heatmap(dist_pivot, 'Centroid distance matrix in PCA space')

                st.markdown("### 🔁 算法稳定性分析")
                _plot_stability(detail_df, suite['stability_bin_df'])
                col1, col2 = st.columns(2)
                with col1:
                    if suite['stability_region_df'] is not None and not suite['stability_region_df'].empty:
                        st.dataframe(suite['stability_region_df'].replace({np.nan: None}), use_container_width=True)
                with col2:
                    if suite['stability_bin_df'] is not None and not suite['stability_bin_df'].empty:
                        st.dataframe(suite['stability_bin_df'].replace({np.nan: None}), use_container_width=True)

                st.markdown("### 📄 明细（每个样本）")
                st.dataframe(detail_df.replace({np.nan: None}), use_container_width=True)

                st.markdown("### 📦 导出结果")
                c1, c2, c3 = st.columns(3)
                with c1:
                    _download_df_button(detail_df, "📥 下载明细CSV", f"benchmark_detail_{method}_top{k}.csv")
                    _download_df_button(suite['confusion_long_df'], "📥 下载混淆矩阵长表", f"benchmark_confusion_long_{method}.csv")
                    _download_df_button(suite['roc_curve_df'], "📥 下载ROC曲线点表", f"benchmark_roc_curve_{method}.csv")
                with c2:
                    _download_df_button(metrics_df, "📥 下载指标表CSV", f"benchmark_metrics_{method}_top{k}.csv")
                    _download_df_button(suite['roc_summary_df'], "📥 下载ROC摘要表", f"benchmark_roc_summary_{method}.csv")
                    _download_df_button(suite['separability_df'], "📥 下载可分离性坐标表", f"benchmark_separability_{method}.csv")
                with c3:
                    _download_df_button(suite['stability_region_df'], "📥 下载稳定性区域表", f"benchmark_stability_region_{method}.csv")
                    _download_df_button(suite['stability_bin_df'], "📥 下载稳定性分层表", f"benchmark_stability_bins_{method}.csv")
                    _download_df_button(suite['probability_df'], "📥 下载概率矩阵表", f"benchmark_probabilities_{method}.csv")

                st.markdown("### 🖼️ 论文图与报告自动导出（Figure1–Figure6 + PDF）")
                try:
                    from reporting import build_benchmark_report_bundle_bytes
                    figure_bundle = build_benchmark_report_bundle_bytes(
                        suite=suite,
                        metadata=st.session_state.get('benchmark_suite_meta') or {},
                        prefix=f"benchmark_{method}",
                    )
                    st.download_button(
                        "📦 下载 Figure1–Figure6 + PDF 图包",
                        figure_bundle,
                        file_name=f"benchmark_figure_report_export_{method}.zip",
                        mime="application/zip",
                    )
                except Exception as export_err:
                    st.warning(f"论文图/报告导出模块生成失败: {export_err}")
            except Exception as e:
                st.error(f"Benchmark失败: {e}")
                import traceback
                st.error(traceback.format_exc())
