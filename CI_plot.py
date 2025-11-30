import re
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
from collections import defaultdict

# ==========================================
# 1. 样式配置 (保持您满意的工程风格)
# ==========================================
def set_paper_style():
    plt.rcParams.update({
        'font.family': 'serif',
        'font.serif': ['Times New Roman', 'DejaVu Serif'],
        'font.size': 12,
        'xtick.direction': 'in',
        'ytick.direction': 'in',
        'xtick.top': True,
        'ytick.right': True,
        'xtick.major.size': 4,
        'ytick.major.size': 4,
        'lines.linewidth': 1.5,
        'lines.markersize': 6, # 稍微加大一点点，跟你的截图对齐
        'legend.fontsize': 10,
        'figure.dpi': 300
    })

# ==========================================
# 2. 数据解析
# ==========================================
def get_dakota_data(filepath):
    raw_data = defaultdict(list)
    pattern = re.compile(r'^\s*([0-9\.eE\+\-]+|nan)\s+([a-zA-Z0-9_\.]+)\s*$')
    with open(filepath, 'r', encoding='utf-8') as f:
        is_reading = False
        for line in f:
            line = line.strip()
            if line.startswith("Active response data"): is_reading = True; continue
            if line.startswith("Active set vector"): continue
            match = pattern.match(line)
            if match and is_reading:
                try: raw_data[match.group(2)].append(float(match.group(1)))
                except ValueError: continue

    rows = []
    split_pattern = re.compile(r'([a-zA-Z_]+.*?)([0-9\.]+)\s*$')
    for label, values in raw_data.items():
        arr = np.array(values)
        if np.all(np.isnan(arr)): continue
        match = split_pattern.match(label)
        if match: series, time = match.group(1), float(match.group(2))
        else: series, time = label, 0
        rows.append({'Series': series, 'Time': time, 'Mean': np.nanmean(arr), 
                     'Lower': np.nanpercentile(arr, 2.5), 'Upper': np.nanpercentile(arr, 97.5)})
    return pd.DataFrame(rows)

# ==========================================
# 3. 绘图函数 (图例逻辑修正版)
# ==========================================
def plot_split_legend(df, keyword_list):
    set_paper_style()
    
    # 筛选并排序
    all_series = df['Series'].unique()
    targets = [s for s in all_series if any(k in s for k in keyword_list)]
    if not targets: return
    targets = sorted(targets)
    
    fig, ax = plt.subplots(figsize=(7, 4.5))
    colors = plt.cm.tab10.colors 
    
    # --- 关键：分别建立两个列表 ---
    line_handles = [] # 存放所有的线
    band_handles = [] # 存放所有的带
    line_labels = []  # 线的名字
    band_labels = []  # 带的名字
    
    for i, name in enumerate(targets):
        data = df[df['Series'] == name].sort_values(by='Time')
        this_color = colors[i % len(colors)]
        
        # 格式化名字：Side Out Middle
        label_clean = name.replace('_', ' ').title()
        
        # 1. 画区间带 (Band)
        band = ax.fill_between(
            data['Time'], data['Lower'], data['Upper'],
            color=this_color, alpha=0.3, edgecolor=None, zorder=1
        )
        
        # 2. 画均值线 (Line)
        # 注意：marker='o' 实心圆点，跟截图一致
        line, = ax.plot(
            data['Time'], data['Mean'],
            color=this_color, linestyle='-', marker='o', 
            markersize=6, zorder=2
        )
        
        # 3. 将对象分别存入两个列表
        line_handles.append(line)
        line_labels.append(label_clean)
        
        band_handles.append(band)
        band_labels.append("95% CI")

    # --- 轴设置 ---
    ax.set_xlabel("Time (h)")
    ax.set_ylabel("Response Value")
    ax.set_xlim(left=0)
    ax.margins(x=0.05)

    # --- 核心图例逻辑 ---
    # 我们将列表合并：[线1, 线2, 线3, ..., 带1, 带2, 带3, ...]
    # 当 ncol=2 时，Matplotlib 会先把第一列（线）填满，再填第二列（带）
    # 从而实现：
    # Line 1   Band 1
    # Line 2   Band 2
    final_handles = line_handles + band_handles
    final_labels = line_labels + band_labels

    ax.legend(
        handles=final_handles, 
        labels=final_labels,
        loc='best',             # 自动寻找最佳位置
        ncol=2,                 # 两列
        frameon=True,           # 显示边框
        framealpha=1.0,         # 背景不透明
        facecolor='white',      # 白底
        edgecolor='black',      # 黑框
        columnspacing=1.5,      # 列之间稍微宽一点，区分明显
        handletextpad=0.5,      # 图标和文字间距
        borderpad=0.5           # 边距
    )

    plt.tight_layout()
    save_name = f"LegendFixed_{'_'.join(keyword_list)}.png"
    plt.savefig(save_name, dpi=300)
    print(f"图表已生成: {save_name}")
    plt.show()

# ==========================================
# 4. 运行
# ==========================================
dakota_file = 'Form_PRCC.out'

import os
if os.path.exists(dakota_file):
    df_result = get_dakota_data(dakota_file)
    
    # 这里填入你想画的关键词，比如 ['side_out']
    # 代码会自动生成三行两列的图例：
    # 第一列：Side Out Low, Side Out Middle, Side Out Up
    # 第二列：95% CI, 95% CI, 95% CI
    plot_split_legend(df_result, keyword_list=['side_out'])
else:
    print("未找到文件")