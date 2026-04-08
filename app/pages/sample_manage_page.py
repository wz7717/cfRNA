from __future__ import annotations

import streamlit as st

from app.shared import init_processor


def display_sample_list():
    st.markdown('<h2 class="sub-header">样本管理</h2>', unsafe_allow_html=True)
    processor = init_processor()
    samples_df = processor.get_all_samples()
    if len(samples_df) == 0:
        st.info("暂无样本，请先上传数据")
        return

    st.dataframe(
        samples_df,
        use_container_width=True,
        column_config={
            "sample_id": st.column_config.TextColumn("样本ID"),
            "subject_id": st.column_config.TextColumn("受试者ID"),
            "species": st.column_config.TextColumn("物种"),
            "diagnosis": st.column_config.TextColumn("诊断"),
            "collection_date": st.column_config.DateColumn("采集日期"),
            "qc_status": st.column_config.TextColumn("QC状态")
        }
    )

    selected_sample = st.selectbox("选择样本进行操作", [""] + samples_df['sample_id'].tolist())
    if not selected_sample:
        return

    col1, col2 = st.columns(2)
    with col1:
        if st.button("🔬 执行溯源分析", key=f"analyze_{selected_sample}"):
            st.session_state.selected_sample = selected_sample
            st.session_state.page = "🔬 溯源分析"
            st.rerun()
    with col2:
        if st.button("📊 查看详细信息", key=f"view_{selected_sample}"):
            info = processor.get_sample_info(selected_sample)
            st.json(info)

        confirm_key = f"confirm_delete_{selected_sample}"
        if confirm_key not in st.session_state:
            st.session_state[confirm_key] = False

        if st.button("🗑️ 删除样本", key=f"delete_{selected_sample}"):
            st.session_state[confirm_key] = True

        if st.session_state[confirm_key]:
            st.warning("⚠️ 确定要删除此样本及其所有数据吗？")
            col_yes, col_no = st.columns(2)
            with col_yes:
                if st.button("确认删除", key=f"yes_{selected_sample}"):
                    processor.delete_sample(selected_sample)
                    st.session_state[confirm_key] = False
                    st.success("已删除")
                    st.rerun()
            with col_no:
                if st.button("取消", key=f"no_{selected_sample}"):
                    st.session_state[confirm_key] = False
