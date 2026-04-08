
from __future__ import annotations

import pandas as pd
import streamlit as st

from app.shared import init_processor


SPECIES_OPTIONS = [
    "Macaca mulatta (恒河猴)",
    "Macaca fascicularis (食蟹猴)",
    "Homo sapiens (人类)",
]


def _safe_select_index(options, value, default=0):
    try:
        return options.index(value)
    except Exception:
        return default


def display_data_upload():
    st.markdown('<h2 class="sub-header">数据上传</h2>', unsafe_allow_html=True)
    processor = init_processor()

    uploaded_file = st.file_uploader(
        "上传 cfRNA 表达数据文件",
        type=['csv', 'tsv', 'txt', 'xlsx'],
        help="必需列：gene_symbol、tpm_value；可选列：read_count 以及样本标签列。",
    )

    df = None
    embedded_meta = {}
    is_valid = False
    if uploaded_file:
        st.success(f"已上传文件: {uploaded_file.name}")
        try:
            if uploaded_file.name.endswith('.csv'):
                df = pd.read_csv(uploaded_file)
            elif uploaded_file.name.endswith(('.tsv', '.txt')):
                df = pd.read_csv(uploaded_file, sep='	')
            elif uploaded_file.name.endswith('.xlsx'):
                df = pd.read_excel(uploaded_file)
            st.dataframe(df.head(10), use_container_width=True)
            embedded_meta = processor.extract_embedded_metadata(df)
            is_valid, errors = processor.validate_expression_data(df)
            if not is_valid:
                st.error("数据验证失败:")
                for error in errors:
                    st.error(f"• {error}")
            else:
                st.success("✓ 数据验证通过")
                if embedded_meta:
                    st.info("已从文件中识别到样本标签/元数据，表单已自动预填。")
        except Exception as e:
            st.error(f"文件读取失败: {e}")

    st.markdown('<h3 class="sub-header">样本元数据</h3>', unsafe_allow_html=True)
    with st.form("metadata_form"):
        col1, col2 = st.columns(2)
        with col1:
            sample_id = st.text_input("样本ID *", value=str(embedded_meta.get('sample_id', 'SAMP0001')))
            subject_id = st.text_input("受试者ID *", value=str(embedded_meta.get('subject_id', 'SUB001')))
            species = st.selectbox(
                "物种 *",
                SPECIES_OPTIONS,
                index=_safe_select_index(SPECIES_OPTIONS, embedded_meta.get('species', SPECIES_OPTIONS[0])),
            )
            age_years = st.number_input("年龄（年）", min_value=0.0, value=float(embedded_meta.get('age_years', 5.0)))
        with col2:
            sex = st.radio("性别", ["Male", "Female", "Unknown"], index=_safe_select_index(["Male", "Female", "Unknown"], embedded_meta.get('sex', 'Unknown'), default=2))
            diagnosis = st.text_input("诊断", value=str(embedded_meta.get('diagnosis', 'Normal')))
            plasma_volume = st.number_input("血浆体积", min_value=0.0, value=float(embedded_meta.get('plasma_volume_ml', 2.0)))
            rin_value = st.number_input("RIN 值", min_value=0.0, max_value=10.0, value=float(embedded_meta.get('rin_value', 8.0)))
        collection_date = st.text_input("采集日期", value=str(embedded_meta.get('collection_date', '2026-03-12')))

        st.markdown("#### 手术/溯源标签")
        col_tag1, col_tag2, col_tag3 = st.columns(3)
        with col_tag1:
            ground_truth_region = st.text_input("真实脑区标签", value=str(embedded_meta.get('ground_truth_region', '')))
            source_type = st.text_input("来源类型", value=str(embedded_meta.get('source_type', 'brain_injury')))
        with col_tag2:
            surgery_region = st.text_input("手术脑区", value=str(embedded_meta.get('surgery_region', '')))
            surgery_side = st.text_input("手术侧别", value=str(embedded_meta.get('surgery_side', 'Left')))
        with col_tag3:
            post_op_day = st.number_input("术后天数", value=float(embedded_meta.get('post_op_day', 7.0)))
            sample_type = st.text_input("样本类型", value=str(embedded_meta.get('sample_type', 'plasma')))

        st.markdown("#### 测序信息")
        col3, col4 = st.columns(2)
        with col3:
            sequencing_platform = st.text_input("测序平台", value=str(embedded_meta.get('sequencing_platform', 'Illumina NovaSeq')))
            library_preparation = st.text_input("文库制备方法", value=str(embedded_meta.get('library_preparation', 'SMARTer Stranded')))
        with col4:
            total_reads = st.number_input("总 reads 数", min_value=0, value=int(embedded_meta.get('total_reads', 50000000)))
            mapping_rate = st.number_input("比对率 (%)", min_value=0.0, max_value=100.0, value=float(embedded_meta.get('mapping_rate', 95.0)))

        submit_button = st.form_submit_button("📤 上传并保存", type="primary")

    if submit_button:
        if not uploaded_file:
            st.error("请先上传表达数据文件")
            return
        if not is_valid:
            st.error("表达数据未通过验证")
            return
        try:
            processed_df = processor.preprocess_expression_data(df)
            metadata = dict(embedded_meta)
            metadata.update({
                "sample_id": sample_id,
                "subject_id": subject_id,
                "species": species,
                "age_years": age_years,
                "sex": sex,
                "diagnosis": diagnosis,
                "sample_type": sample_type,
                "plasma_volume_ml": plasma_volume,
                "collection_date": str(collection_date),
                "extraction_method": metadata.get("extraction_method", "Unknown"),
                "rna_concentration_ng_ul": float(metadata.get("rna_concentration_ng_ul", 0.0) or 0.0),
                "rin_value": rin_value,
                "library_preparation": library_preparation,
                "sequencing_platform": sequencing_platform,
                "total_reads": int(total_reads),
                "mapped_reads": int(metadata.get("mapped_reads", int(total_reads * mapping_rate / 100))),
                "mapping_rate": mapping_rate,
                "ground_truth_region": ground_truth_region,
                "source_type": source_type,
                "surgery_region": surgery_region,
                "surgery_side": surgery_side,
                "post_op_day": post_op_day,
                "gene_id_type": embedded_meta.get('gene_id_type', processed_df['gene_id_type'].iloc[0] if len(processed_df) else None),
                "qc_status": "Pending",
            })
            processor.save_sample_metadata(metadata)
            processor.save_expression_data(sample_id, processed_df)
            st.success(f"✓ 样本 {sample_id} 上传成功！")
            st.info(f"已保存 {len(processed_df)} 条表达记录")
            qc_report = processor.generate_qc_report(sample_id)
            with st.expander("📋 查看质量控制报告"):
                col1, col2, col3 = st.columns(3)
                with col1:
                    st.metric("检测到的基因数", qc_report['basic_stats']['detected_genes'])
                    st.metric("平均 TPM", f"{qc_report['basic_stats']['mean_tpm']:.2f}")
                with col2:
                    st.metric("检出率", f"{qc_report['basic_stats']['detection_rate']:.1f}%")
                    st.metric("中位数 TPM", f"{qc_report['basic_stats']['median_tpm']:.2f}")
                with col3:
                    st.metric("QC 状态", qc_report['status'])
        except Exception as e:
            st.error(f"保存失败: {e}")
