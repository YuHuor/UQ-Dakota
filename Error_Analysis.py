import pandas as pd
import numpy as np
import seaborn as sns
import matplotlib.pyplot as plt

def analyze_dakota_data():
    # 1. 读取数据
    # 注意：根据你贴出的内容，我假设前8列是输入参数，第9列开始是输出结果
    # 如果文件第一行是文本表头（如 %eval_id），请把 header=None 改为 header=0
    try:
        df = pd.read_csv('Form_MOAT.dat', sep='\s+', header=None)
        print("文件读取成功，数据形状:", df.shape)
    except Exception as e:
        print(f"读取文件失败: {e}")
        return

    # 2. 识别输入和输出
    # 假设前8列是你的输入参数（根据你的描述）
    # 既然没有表头，我们自动给它们命名 P1, P2... P8
    input_cols = [f'Param_{i+1}' for i in range(8)]
    df.rename(columns={i: name for i, name in enumerate(input_cols)}, inplace=True)
    
    # 获取第9列（索引为8）作为判断依据
    # 只要这一列是 nan，就认为算例 Dead
    target_col_index = 8
    
    print(f"正在使用第 {target_col_index+1} 列数据判断是否存活...")

    # 3. 标记状态
    # 关键逻辑：检查是否为 NaN
    df['Status'] = df.iloc[:, target_col_index].apply(
        lambda x: 'Dead' if np.isnan(x) else 'Success'
    )

    # 打印统计信息
    print("="*30)
    print("样本存活统计：")
    print(df['Status'].value_counts())
    print("="*30)

    # 4. 绘图：Pairplot (成对关系图)
    # 只有当有'Dead'样本时才画图才有意义
    if 'Dead' in df['Status'].values:
        print("正在绘制诊断图，请稍候...")
        plt.figure(figsize=(20, 20))
        
        # 使用 input_cols 列表只画前8个参数
        g = sns.pairplot(df, vars=input_cols, hue='Status', 
                         palette={'Success': 'green', 'Dead': 'red'},
                         plot_kws={'alpha': 0.7, 's': 40},
                         diag_kind='hist')
        
        g.fig.suptitle("Dakota Failure Diagnosis (Red=NaN/Dead)", y=1.02, fontsize=20)
        plt.show()
        print("绘图完成。请观察红色点集中的区域。")
    else:
        print("警告：未检测到 'Dead' 样本！请检查 target_col_index 是否正确。")

    # 5. (可选) 决策树分析 - 找出“必死”规则
    try:
        from sklearn.tree import DecisionTreeClassifier, export_text
        
        # 准备训练数据
        X = df[input_cols]
        # 1代表活，0代表死
        y = df['Status'].map({'Success': 1, 'Dead': 0}) 
        
        # 训练决策树
        clf = DecisionTreeClassifier(max_depth=3, random_state=42)
        clf.fit(X, y)
        
        print("\n=== 自动诊断报告 (决策树规则) ===")
        print("如果规则显示 class: 0，则代表该条件下仿真大概率失败")
        print(export_text(clf, feature_names=input_cols))
        
    except ImportError:
        print("\n未安装 sklearn，跳过决策树分析。")

if __name__ == "__main__":
    analyze_dakota_data()