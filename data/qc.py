from __future__ import annotations

from typing import Dict
import numpy as np
import pandas as pd
from core.gene_utils import guess_gene_id_type

# ---------------------------------------------------------------------------
# 脑区信号面板：用于评估样本中脑组织来源信号的强度
# 基因选取参考：神经元、星形胶质细胞、少突胶质细胞、小胶质细胞、内皮细胞特异性 marker
# ---------------------------------------------------------------------------
BRAIN_PANEL = [
    'RBFOX3',   # 神经元（NeuN）
    'SNAP25',   # 突触小泡蛋白，神经元
    'SLC17A7',  # 谷氨酸转运体（兴奋性神经元）
    'GAD1',     # GABA 脱羧酶（抑制性神经元）
    'GFAP',     # 星形胶质细胞
    'AQP4',     # 水通道蛋白，星形胶质细胞
    'MBP',      # 髓鞘碱性蛋白，少突胶质细胞
    'MOG',      # 髓鞘少突胶质细胞糖蛋白
    'P2RY12',   # 小胶质细胞特异性嘌呤受体
    'TMEM119',  # 小胶质细胞特异性跨膜蛋白
    'CLDN5',    # 紧密连接蛋白，脑血管内皮细胞
]

# ---------------------------------------------------------------------------
# QC 阈值常量
# 参考来源：cfRNA 质控实践经验 & 溶血/免疫污染文献阈值
#   - 溶血判定（HBB/HBA 比值）：比值 > 5 为轻度溶血，> 20 为重度溶血
#     参考：Tsui et al. 2011, Clinical Chemistry
#   - 免疫污染（PTPRC/CD45 TPM）：> 20 TPM 提示白细胞污染
#   - 脑信号强度（BRAIN_PANEL 均值 TPM）：> 5 视为有效脑来源信号
#     该阈值基于正常血浆 cfRNA 基底水平估算，实际值需根据测序深度调整
# ---------------------------------------------------------------------------
QC_BRAIN_SIGNAL_PASS_THRESHOLD = 5.0    # 脑信号面板均值 TPM > 5 → Pass
QC_BRAIN_SIGNAL_FAIL_THRESHOLD = 0.2    # 脑信号面板均值 TPM ≤ 0.2 → Fail
QC_HEMOLYSIS_PASS_THRESHOLD = 5.0       # HBB/(HBA1+HBA2) 比值 < 5 → Pass
QC_HEMOLYSIS_FAIL_THRESHOLD = 20.0      # HBB/(HBA1+HBA2) 比值 > 20 → Fail（重度溶血）
QC_IMMUNE_PASS_THRESHOLD = 20.0         # PTPRC TPM < 20 → Pass


def compute_sample_qc(df: pd.DataFrame) -> Dict[str, float]:
    """计算样本 QC 指标。

    Args:
        df: 包含 'gene_symbol' 和 'tpm_value' 列的 DataFrame（单样本表达谱）。

    Returns:
        包含各 QC 指标的字典：
          - hemolysis_hbb_hba_ratio: HBB/(HBA1+HBA2) 溶血比值
          - immune_ptprc: PTPRC（CD45）TPM，免疫污染指标
          - albumin_alb: ALB TPM，白蛋白污染指标
          - brain_signal_score: 脑信号面板均值 TPM
          - n_total_genes: 总基因数
          - n_detected_genes: 检测到（TPM > 0）的基因数
          - gene_id_type: 基因 ID 类型推断
          - qc_applicable: QC 是否有效（需要 symbol_like 的基因命名）
    """
    out = {
        'hemolysis_hbb_hba_ratio': float('nan'),
        'immune_ptprc': float('nan'),
        'albumin_alb': float('nan'),
        'brain_signal_score': float('nan'),
        'n_total_genes': float(len(df)),
        'n_detected_genes': (
            float(int((pd.to_numeric(df.get('tpm_value', 0), errors='coerce').fillna(0) > 0).sum()))
            if 'tpm_value' in df.columns
            else float('nan')
        ),
        'gene_id_type': (
            guess_gene_id_type(df['gene_symbol'].astype(str).tolist())
            if 'gene_symbol' in df.columns
            else 'unknown'
        ),
        'qc_applicable': 0.0,
    }
    if 'gene_symbol' not in df.columns or 'tpm_value' not in df.columns:
        return out

    tmp = df[['gene_symbol', 'tpm_value']].copy()
    tmp['gene_symbol'] = tmp['gene_symbol'].astype(str).str.strip()
    tmp['tpm_value'] = pd.to_numeric(tmp['tpm_value'], errors='coerce').fillna(0.0)

    # QC 仅在基因命名为 symbol 格式时有意义
    if out['gene_id_type'] != 'symbol_like':
        return out
    out['qc_applicable'] = 1.0

    s = tmp.groupby('gene_symbol', as_index=True)['tpm_value'].mean()

    def _get(g: str) -> float:
        return float(s.get(g, 0.0))

    hbb = _get('HBB')
    hba = _get('HBA1') + _get('HBA2')
    out['hemolysis_hbb_hba_ratio'] = float(hbb / (hba + 1e-8))
    out['immune_ptprc'] = _get('PTPRC')
    out['albumin_alb'] = _get('ALB')
    out['brain_signal_score'] = float(np.mean([_get(g) for g in BRAIN_PANEL]))
    return out


def grade_sample_qc(qc: Dict[str, float]) -> str:
    """根据 QC 指标给出质量等级：'Pass' / 'Warning' / 'Fail' / 'Unknown'。

    判定逻辑（阈值见模块级常量）：
      - Pass：脑信号充足 AND 无明显溶血 AND 无明显免疫污染
      - Fail：脑信号极低 OR 重度溶血
      - Warning：介于 Pass 和 Fail 之间
      - Unknown：QC 不适用（非 symbol 命名、缺少必要字段）
    """
    if not int(qc.get('qc_applicable', 0)):
        return 'Unknown'

    hem = float(qc.get('hemolysis_hbb_hba_ratio', float('nan')))
    immune = float(qc.get('immune_ptprc', float('nan')))
    brain = float(qc.get('brain_signal_score', float('nan')))

    if not np.isfinite(brain):
        return 'Unknown'

    if (
        brain > QC_BRAIN_SIGNAL_PASS_THRESHOLD
        and hem < QC_HEMOLYSIS_PASS_THRESHOLD
        and immune < QC_IMMUNE_PASS_THRESHOLD
    ):
        return 'Pass'

    if brain <= QC_BRAIN_SIGNAL_FAIL_THRESHOLD or hem > QC_HEMOLYSIS_FAIL_THRESHOLD:
        return 'Fail'

    return 'Warning'
