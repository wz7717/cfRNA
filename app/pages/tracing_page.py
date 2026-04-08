from __future__ import annotations

import io
import json
import traceback

import pandas as pd
import streamlit as st

from app.shared import DB_PATH, init_processor, init_tracer
from data.dao import table_exists, get_atlas_options, get_sigset_options
from app.components.result_cards import render_run_meta, render_primary_metrics
from app.components.plot_panels import make_score_bar, make_fraction_ci_bar, make_stability_bar


def display_source_tracing():
    st.markdown('<h2 class="sub-header">溯源分析</h2>', unsafe_allow_html=True)
    processor = init_processor()
    tracer = init_tracer()

    samples_df = processor.get_all_samples()
    if len(samples_df) == 0:
        st.info("暂无样本，请先上传数据")
        return

    default_index = 0
    if st.session_state.get('selected_sample') in samples_df['sample_id'].tolist():
        default_index = samples_df['sample_id'].tolist().index(st.session_state['selected_sample'])
    sample_id = st.selectbox("选择要分析的样本", samples_df['sample_id'].tolist(), index=default_index)
    if not sample_id:
        return

    cfrna_df = processor.get_sample_expression(sample_id)
    st.info(f"样本 {sample_id} 包含 {len(cfrna_df)} 个基因")

    st.markdown('<h3 class="sub-header">参考与模型参数</h3>', unsafe_allow_html=True)
    colA, colB, colC = st.columns([2, 2, 3])
    atlas_opts = get_atlas_options(DB_PATH)
    atlas_labels = [x[1] for x in atlas_opts]
    atlas_ids = [x[0] for x in atlas_opts]
    atlas_choice = colA.selectbox("Atlas版本", atlas_labels, index=0)
    atlas_id = atlas_ids[atlas_labels.index(atlas_choice)]

    sig_opts = get_sigset_options(DB_PATH, atlas_id)
    sig_labels = [x[1] for x in sig_opts]
    sig_ids = [x[0] for x in sig_opts]
    sig_choice = colB.selectbox("Signature集合（可提升区分度）", sig_labels, index=0)
    sigset_id = sig_ids[sig_labels.index(sig_choice)]
    use_v2 = colC.checkbox("使用发布级引擎(v2)：多信号集成 + Bootstrap CI", value=True)

    with st.expander("模型参数面板（可选）", expanded=False):
        pcol1, pcol2, pcol3, pcol4 = st.columns(4)
        use_value = pcol1.selectbox("输入标准化", ["log1p", "tpm", "zscore"], index=0)
        bootstrap_n = pcol2.slider("Bootstrap次数", 0, 300, 100, step=25)
        bootstrap_gene_frac = pcol3.slider("Bootstrap基因抽样比例", 0.3, 1.0, 0.7, step=0.05)
        l2 = pcol4.number_input("L2正则（NNLS稳定性）", min_value=0.0, value=1e-4, step=1e-4, format="%.5f")
        topk = st.slider("结果返回TopK", 3, 30, 10)

    st.markdown('<h3 class="sub-header">分析方法</h3>', unsafe_allow_html=True)
    analysis_method = st.radio(
        "选择溯源算法",
        ["多信号集成（推荐）", "相关性分析", "NMF去卷积", "标记基因分析"],
        horizontal=True,
    )
    col1, col2 = st.columns(2)
    with col1:
        top_regions = st.slider("返回top N个源区域", min_value=3, max_value=20, value=5)
    with col2:
        use_markers = st.checkbox("仅使用标记基因（legacy路径）", value=False, help="仅对 legacy 算法生效。v2建议使用 signature。")

    if st.button("🚀 开始分析", type="primary"):
        with st.spinner("正在进行溯源分析..."):
            try:
                if use_v2 and analysis_method != "标记基因分析":
                    method_map = {
                        "多信号集成（推荐）": "ensemble",
                        "相关性分析": "correlation",
                        "NMF去卷积": "nnls_simplex",
                    }
                    v2_method = method_map.get(analysis_method, "ensemble")
                    out = tracer.engine_v2.trace(
                        sample_id=sample_id,
                        method=v2_method,
                        sigset_id=sigset_id,
                        atlas_id=int(atlas_id),
                        use_value=use_value,
                        bootstrap_n=int(bootstrap_n),
                        bootstrap_gene_frac=float(bootstrap_gene_frac),
                        l2=float(l2),
                        topk=int(max(topk, top_regions)),
                    )
                    run_id = out.get("run_id")
                    results_rows = out.get("results", [])
                    meta = out.get("meta", {})
                    render_run_meta(meta)
                    if meta.get("warnings"):
                        for w in meta.get("warnings", []):
                            st.warning(w)
                    if meta.get("traceability") in ("low", "insufficient"):
                        st.info(f"当前样本可溯源性: {meta.get('traceability')}；请优先查看 overlap / QC 后再解释排名。")
                    st.success("✓ 分析完成！（v2）")
                    st.markdown('<h3 class="sub-header">主要发现</h3>', unsafe_allow_html=True)
                    render_primary_metrics(results_rows, meta)

                    st.markdown('<h3 class="sub-header">源区域排名</h3>', unsafe_allow_html=True)
                    df_rank = pd.DataFrame(results_rows)
                    rename = {
                        "region_id": "源区域",
                        "rank": "排名",
                        "score": "得分",
                        "confidence": "置信度",
                        "fraction": "贡献比例",
                        "ci_low": "CI下限",
                        "ci_high": "CI上限",
                        "stability": "稳定性(top1频率)",
                        "reconstruction_error": "重建误差(RMSE)",
                    }
                    df_show = df_rank.rename(columns=rename)
                    st.dataframe(df_show.head(top_regions), use_container_width=True, hide_index=True)

                    st.markdown('<h3 class="sub-header">可视化</h3>', unsafe_allow_html=True)
                    viz = df_rank.head(max(10, top_regions)).copy()
                    viz["region"] = viz["region_id"].astype(str)
                    st.plotly_chart(make_score_bar(viz), use_container_width=True)

                    has_ci = ("ci_low" in viz.columns) and ("ci_high" in viz.columns) and viz["ci_low"].notna().any()
                    has_stab = ("stability" in viz.columns) and viz["stability"].notna().any()
                    if has_ci or has_stab:
                        c1, c2 = st.columns(2)
                        if has_ci and "fraction" in viz.columns and viz["fraction"].notna().any():
                            viz_ci = viz.dropna(subset=["fraction"]).copy()
                            viz_ci["err_plus"] = viz_ci["ci_high"] - viz_ci["fraction"]
                            viz_ci["err_minus"] = viz_ci["fraction"] - viz_ci["ci_low"]
                            c1.plotly_chart(make_fraction_ci_bar(viz_ci), use_container_width=True)
                        else:
                            c1.info("该方法/参数未生成 fraction CI（例如 correlation 不输出 fraction）。")
                        if has_stab:
                            viz_st = viz.dropna(subset=["stability"]).copy()
                            c2.plotly_chart(make_stability_bar(viz_st), use_container_width=True)
                        else:
                            c2.info("该方法/参数未生成稳定性（stability）。")

                    st.markdown('<h3 class="sub-header">导出结果</h3>', unsafe_allow_html=True)
                    colx, coly, colz = st.columns(3)
                    with colx:
                        buf = io.BytesIO()
                        df_rank.to_csv(buf, index=False, encoding='utf-8-sig')
                        buf.seek(0)
                        st.download_button("📥 下载CSV", buf.getvalue(), f"v2_results_{sample_id}.csv", "text/csv")
                    with coly:
                        json_str = json.dumps(out, ensure_ascii=False, indent=2)
                        st.download_button("📥 下载JSON", json_str, f"v2_results_{sample_id}.json", "application/json")
                    with colz:
                        if run_id and table_exists(DB_PATH, "analysis_runs"):
                            try:
                                from reporting import export_run_bundle
                                zip_path = export_run_bundle(DB_PATH, run_id)
                                with open(zip_path, "rb") as f:
                                    st.download_button("📦 下载Run报告包(zip)", f, file_name=f"run_{run_id}.zip", mime="application/zip")
                            except Exception as e:
                                st.warning(f"导出Run报告包失败：{e}")
                        else:
                            st.info("当前数据库未启用 analysis_runs/analysis_results，无法导出Run报告包。")
                else:
                    if use_markers:
                        markers = tracer.region_signatures[tracer.region_signatures['is_marker'] == 1]['gene_symbol'].unique()
                        cfrna_df_use = cfrna_df[cfrna_df['gene_symbol'].isin(markers)].copy()
                    else:
                        cfrna_df_use = cfrna_df
                    if analysis_method == "多信号集成（推荐）":
                        results = tracer.integrated_tracing(cfrna_df_use)
                    elif analysis_method == "相关性分析":
                        results = tracer.correlation_based_tracing(cfrna_df_use, top_regions)
                    elif analysis_method == "NMF去卷积":
                        results = tracer.deconvolution_based_tracing(cfrna_df_use, method='NMF')
                    else:
                        results = tracer.marker_gene_based_tracing(cfrna_df_use)
                    tracer.save_tracing_results(sample_id, results)
                    st.success("✓ 分析完成！（legacy）")
                    st.markdown('<h3 class="sub-header">主要发现</h3>', unsafe_allow_html=True)
                    col1, col2, col3 = st.columns(3)
                    with col1:
                        if 'final_ranking' in results and results['final_ranking']:
                            top_source = results['final_ranking'][0]
                            st.metric("最可能来源", f"{top_source[0]}", delta=f"置信度: {top_source[1]:.3f}")
                        elif 'top_regions' in results and results['top_regions']:
                            top_source = results['top_regions'][0]
                            st.metric("最可能来源", f"{top_source[0]}", delta=f"相关系数: {top_source[1]['correlation']:.3f}")
                        elif 'components' in results and results['components']:
                            top_source = list(results['components'].items())[0]
                            st.metric("最可能来源", f"{top_source[0]}", delta=f"贡献度: {top_source[1]:.3f}")
                        else:
                            st.metric("最可能来源", "无法确定", delta=f"置信度: 0.000")
                    with col2:
                        if 'overall_confidence' in results:
                            confidence = results['overall_confidence']
                        elif 'top_regions' in results and results['top_regions']:
                            confidence = abs(results['top_regions'][0][1]['correlation'])
                        else:
                            confidence = 0
                        st.metric("总体置信度", f"{confidence:.3f}")
                    with col3:
                        st.metric("检测基因数", f"{len(cfrna_df_use)}")
                    st.markdown('<h3 class="sub-header">源区域排名</h3>', unsafe_allow_html=True)
                    ranking_df = None
                    if 'final_ranking' in results and results['final_ranking']:
                        ranking_df = pd.DataFrame(results['final_ranking'][:top_regions], columns=['源区域', '综合得分'])
                    elif 'top_regions' in results and results['top_regions']:
                        ranking_df = pd.DataFrame([(r[0], f"{r[1]['correlation']:.3f}") for r in results['top_regions'][:top_regions]], columns=['源区域', '相关性'])
                    elif 'components' in results and results['components']:
                        ranking_df = pd.DataFrame(list(results['components'].items())[:top_regions], columns=['源区域', '贡献度'])
                    if ranking_df is not None:
                        st.dataframe(ranking_df, use_container_width=True, hide_index=True)
                    else:
                        st.info("暂无溯源结果数据")
                    st.markdown('<h3 class="sub-header">导出结果</h3>', unsafe_allow_html=True)
                    col1, col2 = st.columns(2)
                    with col1:
                        if 'final_ranking' in results:
                            export_data = pd.DataFrame(results['final_ranking'], columns=['源区域', '得分'])
                        elif 'top_regions' in results:
                            export_data = pd.DataFrame([[r[0], r[1]['correlation']] for r in results['top_regions']], columns=['源区域', '得分'])
                        else:
                            export_data = pd.DataFrame()
                        buf = io.BytesIO()
                        export_data.to_csv(buf, index=False, encoding='utf-8-sig')
                        buf.seek(0)
                        st.download_button("📥 下载CSV", buf.getvalue(), f"tracing_results_{sample_id}.csv", "text/csv")
                    with col2:
                        json_str = json.dumps(results, ensure_ascii=False, indent=2)
                        st.download_button("📥 下载JSON", json_str, f"tracing_results_{sample_id}.json", "application/json")
            except Exception as e:
                st.error(f"分析失败: {e}")
                st.error(traceback.format_exc())
