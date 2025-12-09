import pandas as pd
import matplotlib.pyplot as plt
import numpy as np
import re
from io import StringIO

# ================= 配置区域 =================
# 输入文件名
file_name = "Mass_Form_PRCC.out"

# Y轴：输入参数的美化名称
custom_names = [
    'core inner', 
    'core middle', 
    'core outer', 
    'central reflector',
    'side reflector'
]

# X轴：选择要绘制的列 (Responses)
# 这里有 45 列
selected_cols = [
    'Inner_core1.0','Middle_core1.0','Outer_core1.0','Inner_bypass1.0','Outer_bypass1.0'
]
# ===========================================

# 1. 读取文件
with open(file_name, 'r') as f:
    lines = f.readlines()

start_idx = None
end_idx = None

for i, line in enumerate(lines):
    if "Partial Rank Correlation Matrix" in line:
        col_names = lines[i + 1].strip().split()
        start_idx = i + 2
        continue
    if start_idx is not None and re.match(r"^-{5,}", line.strip()):
        end_idx = i
        break

if start_idx is None:
    raise ValueError("未找到 'Partial Rank Correlation Matrix' 段落！")
if end_idx is None:
    end_idx = len(lines)

# 2. 提取数据
data = {}
for line in lines[start_idx:end_idx]:
    line = line.strip()
    if not line: continue
    parts = line.split()
    if parts[0].lower() in ("total", "sum", "average", "mean"): continue

    try:
        param_name = parts[0].replace(':', '')
        values = []
        for x in parts[1:]:
            clean_x = x.replace(',', '').replace(';', '')
            try:
                values.append(float(clean_x))
            except ValueError:
                continue 
        if values:
            data[param_name] = values
    except Exception:
        continue

# 3. 转为 DataFrame
try:
    df = pd.DataFrame(data, index=col_names).T
except ValueError:
    df = pd.DataFrame.from_dict(data, orient='index')
    if df.shape[1] == len(col_names):
        df.columns = col_names

# 4. 筛选列 (自适应)
available_cols = [c for c in selected_cols if c in df.columns]
if not available_cols:
    raise ValueError(f"未找到指定的列。可用列: {df.columns.tolist()}")

df_plot = df[available_cols].copy()

# === 自动匹配 Y 轴行名 ===
original_index = df_plot.index.tolist()
final_labels = []
for i in range(len(df_plot)):
    if i < len(custom_names):
        final_labels.append(custom_names[i])
    else:
        final_labels.append(original_index[i]) # 超出的部分用原名
df_plot.index = final_labels

# 5. 绘图设置
plt.rcParams.update({
    "font.family": "serif",
    "font.serif": ["Times New Roman", "STIX", "DejaVu Serif"],
    "mathtext.fontset": "stix",
    "axes.labelsize": 12,
    "axes.titlesize": 14,
    "xtick.labelsize": 9,  # 稍微调小一点以容纳更多列
    "ytick.labelsize": 10,
    "axes.linewidth": 0.8,
    "lines.linewidth": 1.5,
})

num_rows = len(df_plot.index)
num_cols = len(df_plot.columns)

# 动态调整尺寸：因为列很多，宽度需要增加
cell_w = 0.8  # 每个单元格的宽度
cell_h = 0.8  # 每个单元格的高度
fig_w = max(10, cell_w * num_cols) # 最小宽度10，防止太窄
fig_h = max(4, cell_h * num_rows)

fig, ax = plt.subplots(figsize=(fig_w, fig_h))

cmap = plt.get_cmap('viridis')
im = ax.imshow(df_plot.values, cmap=cmap, vmin=-1, vmax=1)

# 动态计算字体大小 (列太多时字要小一点)
dynamic_font_size = max(7, 120 / num_cols) 

# 添加数值
for i in range(num_rows):
    for j in range(num_cols):
        value = df_plot.values[i, j]
        # 只显示数值，如果太密可以考虑不显示或者只显示 > 0.x 的
        ax.text(j, i, f"{value:.2f}",
                ha='center', va='center',
                color='black' if value > 0 else 'white',
                fontsize=dynamic_font_size)

# 配置 X 轴
ax.set_xticks(np.arange(num_cols))
# === 关键修改：直接使用列名作为标签，而不是手写 ===
ax.set_xticklabels(df_plot.columns, rotation=90, ha='center', va='top') 

# 配置 Y 轴
ax.set_yticks(np.arange(num_rows))
ax.set_yticklabels(df_plot.index)

ax.tick_params(top=False, bottom=True, labeltop=False, labelbottom=True, direction='in')
ax.set_xlabel('Responses', fontsize=12, labelpad=10)
ax.set_ylabel('Input Parameters', fontsize=12, labelpad=10)

# 色条
cbar = plt.colorbar(im, ax=ax, fraction=0.046, pad=0.04)
cbar.set_label('Partial Rank Correlation Coefficient (PRCC)', fontsize=10)

fig.tight_layout()
plt.savefig("PRCC_matrix_45cols.pdf", bbox_inches='tight', dpi=300)
plt.show()

print("绘图完成！")