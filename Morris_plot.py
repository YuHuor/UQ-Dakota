import pandas as pd
import matplotlib.pyplot as plt
import matplotlib.cm as cm  # 导入 colormap 模块
import numpy as np
import os
import re

def sanitize_filename(name):
    """
    将字符串中的非法文件字符替换为下划线
    """
    return re.sub(r'[<>:"/\\|?*]', '_', str(name))

def configure_publication_style():
    """
    配置 Matplotlib 以符合期刊论文出版标准
    """
    plt.rcParams['font.family'] = 'serif'
    plt.rcParams['font.serif'] = ['Times New Roman'] + plt.rcParams['font.serif']
    plt.rcParams['mathtext.fontset'] = 'stix'
    
    plt.rcParams.update({
        'font.size': 12,
        'axes.labelsize': 14,
        'axes.titlesize': 14,
        'xtick.labelsize': 12,
        'ytick.labelsize': 12,
        'legend.fontsize': 10,
        'lines.linewidth': 1.5,
        'axes.linewidth': 1.0,
        'grid.alpha': 0.4,
        'savefig.dpi': 300
    })

def plot_morris_from_csv(csv_file, output_dir="plots"):
    """
    读取 CSV 并绘制 Morris 分析图（图例版）
    """
    if not os.path.exists(csv_file):
        print(f"错误: 找不到文件 {csv_file}")
        return

    print(f"正在读取数据: {csv_file} ...")
    df = pd.read_csv(csv_file)

    required_cols = ['Output', 'Parameter', 'mu_star_norm', 'sigma_norm']
    for col in required_cols:
        if col not in df.columns:
            print(f"错误: CSV 文件缺少必要的列 '{col}'。")
            return

    if not os.path.exists(output_dir):
        os.makedirs(output_dir)

    configure_publication_style()

    outputs = df['Output'].unique()
    
    for out_name in outputs:
        print(f"正在绘制响应变量: {out_name}")
        
        sub_df = df[df['Output'] == out_name].copy()
        sub_df = sub_df.dropna(subset=['mu_star_norm', 'sigma_norm'])
        
        if sub_df.empty:
            print(f"警告: {out_name} 没有有效数据，跳过。")
            continue

        # --- 修改点：调整画布大小以容纳右侧图例 ---
        # 宽度增加到 8 或者 9，给图例留空间
        fig, ax = plt.subplots(figsize=(8.5, 5.5))

        x = sub_df['mu_star_norm'].values
        y = sub_df['sigma_norm'].values
        labels = sub_df['Parameter'].values
        
        # 确定坐标轴范围
        max_lim = max(x.max(), y.max(), 1.0) * 1.1
        line_x = np.linspace(0, max_lim, 100)

        # 绘制辅助线 (灰色虚线)
        # zorder 设置得比较小，保证线在点下面
        ax.plot(line_x, line_x, '--', color='lightgray', linewidth=1.2, zorder=1, label=r'$\sigma = \mu^*$')
        ax.plot(line_x, 0.5 * line_x, ':', color='lightgray', linewidth=1.2, zorder=1, label=r'$\sigma = 0.5\mu^*$')
        ax.plot(line_x, 0.1 * line_x, '-.', color='lightgray', linewidth=1.2, zorder=1, label=r'$\sigma = 0.1\mu^*$')

        # --- 修改点：生成颜色并循环绘制 ---
        # 使用 tab20 颜色表，它有20种区分度很高的颜色
        # 如果参数超过20个，颜色会循环使用
        num_params = len(labels)
        colors = cm.tab20(np.linspace(0, 1, num_params)) if num_params <= 20 else cm.nipy_spectral(np.linspace(0, 1, num_params))

        for i in range(num_params):
            ax.scatter(x[i], y[i], 
                       color=colors[i], 
                       s=100,           # 点稍微大一点
                       alpha=0.9,       # 不透明度
                       edgecolors='black', # 黑色描边增加对比度
                       linewidths=0.8, 
                       zorder=10,       # 保证点在最上层
                       label=labels[i]) # 这里设置 Label，用于生成图例

        # 装饰图表
        ax.set_xlabel(r'Normalized Mean Effect ($\mu^*_{norm}$)', fontweight='bold')
        ax.set_ylabel(r'Normalized Interaction ($\sigma_{norm}$)', fontweight='bold')
        ax.set_title(f'{out_name}', pad=10, fontweight='bold')

        ax.set_xlim(0, max_lim)
        ax.set_ylim(0, max_lim)
        ax.grid(True, linestyle='--', which='major', alpha=0.3)

        # --- 修改点：放置图例在图表外侧 ---
        # bbox_to_anchor=(1.02, 1): 放在轴的右侧稍微偏右一点，顶部对齐
        # borderaxespad=0.: 减少留白
        legend = ax.legend(bbox_to_anchor=(1.02, 1), 
                           loc='upper left', 
                           borderaxespad=0.,
                           title="Parameters",
                           frameon=True, 
                           edgecolor='lightgray')
        # 设置图例标题样式
        legend.get_title().set_fontweight('bold')

        safe_out_name = sanitize_filename(out_name)
        
        # 保存图片
        # bbox_inches='tight' 非常重要，它会自动扩展图片边界以包含外置图例
        png_path = os.path.join(output_dir, f"Morris_{safe_out_name}.png")
        plt.savefig(png_path, dpi=300, bbox_inches='tight')
        
        pdf_path = os.path.join(output_dir, f"Morris_{safe_out_name}.pdf")
        plt.savefig(pdf_path, format='pdf', bbox_inches='tight')
        
        print(f"  -> 已保存: {png_path}")
        
        plt.close(fig)

    print("\n所有绘图完成！")

if __name__ == "__main__":
    CSV_FILE_PATH = "morris_stats.csv" 
    plot_morris_from_csv(CSV_FILE_PATH)