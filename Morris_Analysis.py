import re
import numpy as np
import pandas as pd
from collections import defaultdict

# ============================================================== 
# 读取 Dakota results.out
# ==============================================================
def parse_results_file(filename):
    """
    解析 Dakota results.out 文件
    返回：
    - inputs[eid] = {param: value}
    - outputs[eid] = {response: value}
    仿真失败或不可解析的值使用 np.nan
    """
    inputs = {}
    outputs = {}

    number_regex = r"([+-]?\d+(?:\.\d*)?(?:[Ee][+-]?\d+)?)"

    with open(filename, "r") as f:
        lines = f.readlines()

    i = 0
    while i < len(lines):
        line = lines[i]

        # ================= 输入参数 =================
        if "Begin Evaluation" in line:
            try:
                eid = int(line.split()[-1])
            except:
                i += 1
                continue
            i += 1

            # 寻找 Parameters for evaluation
            while i < len(lines) and "Parameters for evaluation" not in lines[i]:
                i += 1
            i += 1  # 跳过 Parameters for evaluation

            params = {}
            while i < len(lines):
                param_line = lines[i].strip()
                if param_line == "" or param_line.startswith("("):
                    break
                m = re.match(number_regex + r"\s+(.+)", param_line)
                if m:
                    val_str = m.group(1)
                    name = m.group(2).strip()
                    try:
                        val = float(val_str)
                    except:
                        val = np.nan
                    params[name] = val
                i += 1
            inputs[eid] = params
            continue

        # ================= 输出响应 =================
        if "Active response data for evaluation" in line:
            try:
                eid = int(line.split()[-1].replace(":", ""))
            except:
                i += 1
                continue
            i += 2  # 跳过 Active set vector 行

            res = {}
            while i < len(lines):
                resp_line = lines[i].strip()
                if resp_line == "" or "Active response" in resp_line:
                    break
                m = re.match(number_regex + r"\s+(.+)", resp_line)
                if m:
                    val_str = m.group(1)
                    name = m.group(2).strip()
                    try:
                        val = float(val_str)
                    except:
                        val = np.nan
                    res[name] = val
                i += 1
            outputs[eid] = res
            continue

        i += 1

    return inputs, outputs

# ===================================================================
# 自动识别 Morris 轨迹
# ===================================================================
def detect_morris_trajectories(inputs):
    eids = sorted(inputs.keys())
    trajectories = []
    current = [eids[0]]

    for i in range(1, len(eids)):
        p_prev = inputs[eids[i-1]]
        p_curr = inputs[eids[i]]

        diff_count = sum(p_prev[k] != p_curr[k] for k in p_prev)
        if diff_count == 1:
            current.append(eids[i])
        else:
            trajectories.append(current)
            current = [eids[i]]

    if current:
        trajectories.append(current)
    return trajectories

# ===================================================================
# 输入参数归一化（自动扫描 min/max）
# ===================================================================
def compute_param_ranges(inputs):
    ranges = {}
    for eid, param_dict in inputs.items():
        for p, v in param_dict.items():
            if p not in ranges:
                ranges[p] = [float("inf"), -float("inf")]
            ranges[p][0] = min(ranges[p][0], v)
            ranges[p][1] = max(ranges[p][1], v)
    return {p: (mn, mx) for p, (mn, mx) in ranges.items()}

def normalize_inputs(inputs):
    ranges = compute_param_ranges(inputs)
    norm_inputs = {}

    for eid, param_dict in inputs.items():
        norm_inputs[eid] = {}
        for p, v in param_dict.items():
            pmin, pmax = ranges[p]
            if pmax == pmin:
                norm_inputs[eid][p] = 0.0
            else:
                norm_inputs[eid][p] = (v - pmin) / (pmax - pmin)
    return norm_inputs, ranges

# ===================================================================
# 计算所有 EE
# ===================================================================
def compute_all_EE(inputs, outputs, trajectories):
    # === 修改开始：智能获取 output 名称 ===
    all_output_names = []
    for eid, data in outputs.items():
        if data: # 如果字典不为空
            all_output_names = list(data.keys())
            print(f"Debug: 使用 ID {eid} 作为输出变量模板，共找到 {len(all_output_names)} 个输出变量。")
            break
    
    if not all_output_names:
        print("Error: 所有 Evaluation 的输出都是空的！无法计算 EE。")
        return {}
    # === 修改结束 ===
    all_param_names = list(next(iter(inputs.values())).keys())
    # === 定义要过滤的无效值 ===
    INVALID_VALUE = 1e3
    EE_dict = {out: {p: [] for p in all_param_names} for out in all_output_names}
    for traj in trajectories:
        for i in range(len(traj) - 1):
            eid1 = traj[i]
            eid2 = traj[i + 1]
            p1 = inputs[eid1]
            p2 = inputs[eid2]
            changed = [k for k in p1 if p1[k] != p2[k]]
            if len(changed) != 1:
                continue
            changed_param = changed[0]
            delta = p2[changed_param] - p1[changed_param]
            if delta == 0:
                continue
            for out in all_output_names:
                try:
                    y1 = outputs[eid1][out]
                    y2 = outputs[eid2][out]

                    # 1. 检查是否为 NaN
                    if np.isnan(y1) or np.isnan(y2):
                        continue
                    # 2. 检查是否等于 1e3 
                    # 只要 y1 或 y2 中有一个是 1000，就跳过这个 EE 的计算
                    if np.isclose(y1, INVALID_VALUE) or np.isclose(y2, INVALID_VALUE):
                        continue

                    EE = (y2 - y1) / delta

                    EE_dict[out][changed_param].append(EE)
                except:
                    continue
    print(EE_dict)
    return EE_dict

# ===================================================================
# 计算 Morris 统计指标
# ===================================================================
import numpy as np

def compute_morris_stats(EE_dict, normalize=True):
    """
    计算 Morris 分析统计量，并支持归一化。
    
    Args:
        EE_dict: 包含基本效应(EE)的字典，结构通常为 {output_name: {param_name: [ee_values...]}}
        normalize: 是否进行归一化处理 (默认 True)
    
    Returns:
        statistics: 包含统计结果的字典
    """
    statistics = {}
    
    # 1. 第一步：计算原始统计量
    for out, param_data in EE_dict.items():
        statistics[out] = {}
        
        # 用于记录该 output 下所有参数中最大的 mu_star，用于后续归一化
        max_mu_star_for_this_output = 0.0
        
        for p, EE_list in param_data.items():
            # 如果因为过滤导致列表为空，直接跳过或赋值 NaN
            if len(EE_list) == 0:
                statistics[out][p] = {
                    "mu_star": np.nan,
                    "sigma": np.nan,
                    "mu": np.nan,
                    # 归一化字段先给 NaN
                    "mu_star_norm": np.nan,
                    "sigma_norm": np.nan
                }
                continue
            
            EE_arr = np.array(EE_list)
            
            # 计算基础统计量
            mu_star = np.mean(np.abs(EE_arr))
            # 使用 ddof=1 计算样本标准差
            sigma = np.std(EE_arr, ddof=1) if len(EE_arr) > 1 else 0.0
            mu = np.mean(EE_arr)
            
            statistics[out][p] = {
                "mu_star": mu_star,
                "sigma": sigma,
                "mu": mu
            }
            
            # 更新当前输出下的最大 mu_star
            if not np.isnan(mu_star) and mu_star > max_mu_star_for_this_output:
                max_mu_star_for_this_output = mu_star

        # 2. 第二步：执行归一化 (如果开启且最大值有效)
        # 我们针对每一个 output 独立进行归一化
        if normalize and max_mu_star_for_this_output > 0:
            scale_factor = max_mu_star_for_this_output
            
            for p in statistics[out]:
                # 跳过无效数据的参数
                if np.isnan(statistics[out][p]["mu_star"]):
                    continue
                
                # 核心逻辑：mu_star 和 sigma 使用同一个分母进行缩放
                # 这样保留了 sigma/mu_star 的相对比例（变异系数）
                statistics[out][p]["mu_star_norm"] = statistics[out][p]["mu_star"] / scale_factor
                statistics[out][p]["sigma_norm"] = statistics[out][p]["sigma"] / scale_factor
                
                # mu 也顺便归一化，虽然 Morris 图主要用前两个
                statistics[out][p]["mu_norm"] = statistics[out][p]["mu"] / scale_factor
        
        elif normalize:
            # 如果开启归一化但 max_mu_star 为 0 (说明所有 EE 都是 0)，则归一化结果也是 0
            for p in statistics[out]:
                 if not np.isnan(statistics[out][p]["mu_star"]):
                    statistics[out][p]["mu_star_norm"] = 0.0
                    statistics[out][p]["sigma_norm"] = 0.0
                    statistics[out][p]["mu_norm"] = 0.0

    return statistics
# ===================================================================
# 保存输入输出到 CSV
# ===================================================================
def save_inputs_outputs_to_csv(inputs, outputs, input_file="inputs.csv", output_file="outputs.csv"):
    df_inputs = pd.DataFrame.from_dict(inputs, orient="index").sort_index()
    df_inputs.index.name = "Evaluation ID"
    df_inputs.to_csv(input_file)

    df_outputs = pd.DataFrame.from_dict(outputs, orient="index").sort_index()
    df_outputs.index.name = "Evaluation ID"
    df_outputs.to_csv(output_file)

# ===================================================================
# 保存统计结果到 CSV
# ===================================================================
def save_stats_to_csv(stats, filename="morris_stats.csv"):
    rows = []
    for out, param_data in stats.items():
        for p, s in param_data.items():
            # 使用 .get() 方法，防止字典里没有 norm 字段时报错
            rows.append({
                "Output": out,
                "Parameter": p,
                "mu_star": s["mu_star"],
                "mu_star_norm": s.get("mu_star_norm", np.nan), # 新增：保存归一化均值
                "sigma": s["sigma"],
                "sigma_norm": s.get("sigma_norm", np.nan),     # 新增：保存归一化标准差
                "mu": s["mu"]
            })
    
    df_stats = pd.DataFrame(rows)
    
    # 调整一下列的顺序，把相关的放在一起看起来更舒服（可选）
    columns_order = ["Output", "Parameter", "mu_star", "mu_star_norm", "sigma", "sigma_norm", "mu"]
    # 确保只选择存在的列（防止某种情况下没有norm）
    existing_cols = [c for c in columns_order if c in df_stats.columns]
    df_stats = df_stats[existing_cols]
    
    df_stats.to_csv(filename, index=False)


# ===================================================================
# 主流程
# ===================================================================
def main():
    filename = "Form_MOAT.out"

    inputs, outputs = parse_results_file(filename)
    inputs, ranges = normalize_inputs(inputs)

    save_inputs_outputs_to_csv(inputs, outputs) # 根据需要开启

    trajectories = detect_morris_trajectories(inputs)

    EE_dict = compute_all_EE(inputs, outputs, trajectories)

    # 1. 只计算一次，开启归一化
    print("Computing Morris statistics...")
    stats = compute_morris_stats(EE_dict, normalize=True)

    # 2. 打印检查 (使用刚才计算好的 stats)
    # 随便取一个 output 和一个 parameter 来打印对比，确保数据没问题
    try:
        first_out = list(stats.keys())[0]
        first_param = list(stats[first_out].keys())[0]
        data = stats[first_out][first_param]
        
        print(f"--- 检查参数: {first_param} (Output: {first_out}) ---")
        print(f"原始均值 (mu_star):      {data['mu_star']}")     
        print(f"归一化均值 (mu_star_norm): {data.get('mu_star_norm')}") 
    except IndexError:
        print("数据为空，无法进行打印检查")

    # 3. 保存结果 (新的 save 函数会把 norm 值也存进去)
    save_stats_to_csv(stats, filename="morris_stats.csv")
    return stats

if __name__ == "__main__":
    main()