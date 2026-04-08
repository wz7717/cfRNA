from __future__ import annotations

import plotly.express as px
import plotly.graph_objects as go


def make_score_bar(viz):
    fig = px.bar(viz, x='score', y='region', orientation='h', title='源区域排名（score）')
    fig.update_layout(height=450)
    return fig


def make_fraction_ci_bar(viz_ci):
    fig = go.Figure()
    fig.add_trace(go.Bar(
        x=viz_ci['fraction'], y=viz_ci['region'], orientation='h',
        error_x=dict(type='data', symmetric=False, array=viz_ci['err_plus'], arrayminus=viz_ci['err_minus']),
        name='fraction'
    ))
    fig.update_layout(title='贡献比例（Simplex-NNLS）及 95% CI', height=450)
    return fig


def make_stability_bar(viz_st):
    fig = px.bar(viz_st, x='stability', y='region', orientation='h', title='Bootstrap稳定性（NNLS fraction Top1频率）')
    fig.update_layout(height=450, xaxis=dict(range=[0,1]))
    return fig
