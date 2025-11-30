#!/usr/bin/env python3
# -*- coding: utf-8 -*-

import subprocess
import sys
import csv
import os
import shutil

os.environ["OPENBLAS_NUM_THREADS"] = "1"
os.environ["OMP_NUM_THREADS"] = "1"

# ========== 配置：形阻系数因子 ==========
#  key:   (组件名, 参数名)
#  value: { 因子序号(index) : [需要乘该因子的 K 下标(1-based)] }
K_FACTOR_GROUPS = {
    ('Top', 'K'): {
        1: [3, 4, 5],   # Top 组件里，K_factor_1 作用到 K 的第 3~5 个值
        # 如果以后需要更多组，可以继续加：
        2: [6, 7, 8, 9],
        3: [10, 11, 12, 13],
        4: [2],
        5: [14]
    }
}
# =====================================

MULTIPLY_FACTORS = {
    ('Ceram', 'emissivity'): 
    [
        ('gap_1_in', 'emissivity1'),
        ('gap_1_out', 'emissivity2'),
        ('gap_2_in', 'emissivity1'),
        ('gap_2_out', 'emissivity2'),
        ('gap_3_in', 'emissivity1'),
        ('gap_3_out', 'emissivity2'),
        ('gap_4_in', 'emissivity1'),
        ('gap_4_out', 'emissivity2'),
        ('gap_5_in', 'emissivity1'),
        ('gap_5_out', 'emissivity2'),
        ('gap_6_in', 'emissivity1'),
        ('gap_6_out', 'emissivity2'),
        ('gap_7_in', 'emissivity1'),
        ('gap_7_out', 'emissivity2'),
        ('gap_8_in', 'emissivity1'),
        ('gap_8_out', 'emissivity2'),
        ('gap_9_in', 'emissivity1'),
        ('gap_9_out', 'emissivity2'),
        ('gap_10_in', 'emissivity1'),
        ('gap_10_out', 'emissivity2')
    ],
    ('G348','emissivity'):
    [
        ('gap_1_in', 'emissivity2'),
        ('gap_1_out', 'emissivity1'),
        ('gap_2_in', 'emissivity2'),
        ('gap_2_out', 'emissivity1'),
        ('gap_3_in', 'emissivity2'),
        ('gap_3_out', 'emissivity1'),
        ('gap_4_in', 'emissivity2'),
        ('gap_4_out', 'emissivity1'),
        ('gap_5_in', 'emissivity2'),
        ('gap_5_out', 'emissivity1'),
        ('gap_6_in', 'emissivity2'),
        ('gap_6_out', 'emissivity1'),
        ('gap_7_in', 'emissivity2'),
        ('gap_7_out', 'emissivity1'),
        ('gap_8_in', 'emissivity2'),
        ('gap_8_out', 'emissivity1'),
        ('gap_9_in', 'emissivity2'),
        ('gap_9_out', 'emissivity1'),
        ('gap_10_in', 'emissivity2'),
        ('gap_10_out', 'emissivity1')
    ]
}

class HTGRDriver:
    def __init__(self,
                 params_file=None,
                 template_xml="HTTF_SAMall_trans9.xml",
                 results_file=None):
        # Dakota 调用时传入参数文件和结果文件
        self.params_file = params_file or (sys.argv[1] if len(sys.argv) > 1 else "params.in")
        self.results_file = results_file or (sys.argv[2] if len(sys.argv) > 2 else "results.out")
        self.model_Failed = False  # 模型失败标志

        # evaluation 目录
        eval_dir = os.path.dirname(os.path.abspath(self.results_file)) or os.getcwd()
        os.makedirs(eval_dir, exist_ok=True)

        # 模板及必需文件路径
        base_dir = "/home/huyu/RETA/Dakota/bash/HTTF"
        template_xml_path = os.path.join(base_dir, template_xml)
        if not os.path.exists(template_xml_path):
            raise FileNotFoundError(f"模板 XML 文件不存在: {template_xml_path}")

        # 拷贝模板及必要文件
        self.input_file = os.path.join(eval_dir, "HTTF_SAMall_trans9_run.xml")
        self.csv_output = os.path.join(eval_dir, "HTTF_SAMall_trans9_run.csv")
        if not os.path.exists(self.input_file):
            shutil.copy(template_xml_path, self.input_file)

        for src_name in ["iapwstable.bin", "HTTF_SAMall_steady9.res"]:
            src = os.path.join(base_dir, "model_files", src_name)
            dst = os.path.join(eval_dir, src_name)
            if not os.path.exists(dst):
                shutil.copy(src, dst)

        self.input_params = {}
        self.output_params = {}

    # -------------------- 读取参数 --------------------
    def read_params(self):
        try:
            params = {}  # { (comp, param) : { index : value } }

            with open(self.params_file, "r") as f:
                for line in f:
                    line = line.strip()
                    if not line or line.startswith("#"):
                        continue
                    parts = line.split()
                    if len(parts) != 2:
                        continue
                    val_str, name = parts
                    try:
                        val = float(val_str)
                    except:
                        continue
                    # name 格式： Comp:Param 或 Comp:Param_3
                    if ":" not in name:
                        continue
                    comp, raw_param = name.split(":", 1)
                    comp = comp.strip()
                    raw_param = raw_param.strip()
                    # 判断是否包含 "_"，用于向量索引
                    if "_" in raw_param:
                        base_param, idx_str = raw_param.rsplit("_", 1)
                        if idx_str.isdigit():
                            index = int(idx_str)
                        else:
                            continue
                    else:
                        base_param = raw_param
                        index = 1  # 默认修改第一个
                    key = (comp, base_param)
                    if key not in params:
                        params[key] = {}
                    params[key][index] = val
            if not params:
                raise ValueError("未读取到任何参数")
            self.input_params = params
        except Exception as e:
            sys.stderr.write(f"[WARNING] 读取参数失败: {e}\n")
            self.model_Failed = True

    # -------------------- 替换 XML 参数 --------------------
    def replace_param(self):
        if self.model_Failed:
            return
        try:
            with open(self.input_file, "r") as f:
                lines = f.readlines()
            new_lines = []
            inside_component = None
            # self.input_params 结构：
            # { ("Comp","Param") : { index : value } }
            param_map = self.input_params

            # ----- 计算每个 (组件, 参数) 需要乘的系数列表 -----
            # result: { (target_comp, target_param) : [factor1, factor2, ...] }
            param_factor_map = {}
            for dakota_key, targets in MULTIPLY_FACTORS.items():
                if dakota_key in param_map:
                    # param_map[dakota_key] 形如 {1: value}，我们只取那个 value
                    factor_dict = param_map[dakota_key]
                    if not factor_dict:
                        continue
                    factor_value = list(factor_dict.values())[0]
                    for tgt_comp, tgt_param in targets:
                        param_factor_map.setdefault((tgt_comp, tgt_param), []).append(factor_value)


            for line in lines:
                stripped = line.strip()

                # =====================
                # 检测进入组件：<C name="Comp">
                # =====================
                if stripped.startswith("<C"):
                    inside_component = None
                    # 直接从这一行解析 name="..." 的组件名
                    name_pos = stripped.find('name="')
                    if name_pos != -1:
                        name_start = name_pos + len('name="')
                        name_end = stripped.find('"', name_start)
                        comp_name_in_line = stripped[name_start:name_end]

                        # 无论是否在 param_map 里，只要和我们关心的一致，就进入组件
                        inside_component = comp_name_in_line

                # 离开组件
                if inside_component and stripped.startswith("</C>"):
                    inside_component = None

                # =====================
                # 在组件内处理参数修改
                # =====================
                if inside_component:
                    comp_name = inside_component

                    # ---------- 1. 通用：对配置了系数的参数乘以因子  ----------
                    if "=" in stripped:
                        left = stripped.split("=", 1)[0].strip()   # 参数名，如 "length" 或 "emissivity2"
                        key = (comp_name, left)
                        if key in param_factor_map:
                            factors = param_factor_map[key]  # 可能是 [f] 或 [f1, f2, ...]
                            parts = stripped.split("=", 1)
                            param_name = parts[0].strip()
                            value_tokens = parts[1].strip().split()

                            new_values = []
                            for tok in value_tokens:
                                try:
                                    val = float(tok)
                                    for f in factors:
                                        val *= f
                                    new_values.append(str(val))
                                except ValueError:
                                    # 非数字就原样保留
                                    new_values.append(tok)

                            newline = f"{param_name} = {' '.join(new_values)}\n"
                            new_lines.append(newline)
                            continue  # 这一行已经处理完，跳过下面的其它逻辑

                    # ---------- 2. 特殊处理：K 行 + K_factor ----------
                    if stripped.startswith("K "):   # 匹配参数名为 K 的行
                        # 拆分 key 和 values
                        parts = stripped.split("=", 1)
                        if len(parts) == 2:
                            key = parts[0].strip()         # "K" 及其后面的空格
                            values = parts[1].strip().split()  # ['10','10',...]
                        else:
                            new_lines.append(line)
                            continue

                        # 1) 应用 K_factor 因子
                        from_config = K_FACTOR_GROUPS.get((comp_name, "K"), {})
                        factor_dict = param_map.get((comp_name, "K_factor"), {})

                        float_vals = []
                        for v in values:
                            try:
                                float_vals.append(float(v))
                            except ValueError:
                                float_vals.append(v) 

                        for factor_index, factor_value in factor_dict.items():
                            target_indices = from_config.get(factor_index, [])
                            for idx in target_indices:
                                if 1 <= idx <= len(float_vals) and isinstance(float_vals[idx-1], (int, float)):
                                    float_vals[idx-1] = float_vals[idx-1] * factor_value

                        # 2) 允许直接赋值 (可选)
                        direct_k_dict = param_map.get((comp_name, "K"), {})
                        for idx, new_val in direct_k_dict.items():
                            if 1 <= idx <= len(float_vals):
                                float_vals[idx-1] = new_val

                        new_values = [str(v) for v in float_vals]
                        newline = f"{key} = {' '.join(new_values)}\n"
                        new_lines.append(newline)
                        continue

                    # ---------- 3. 特殊处理：K_reverse 行 (新增功能) ----------
                    elif stripped.startswith("K_reverse"):
                        parts = stripped.split("=", 1)
                        if len(parts) == 2:
                            key = parts[0].strip()
                            values = parts[1].strip().split()
                        else:
                            new_lines.append(line)
                            continue

                        # === 关键：强制读取 "K" 的配置，实现与 K 同步 ===
                        from_config = K_FACTOR_GROUPS.get((comp_name, "K"), {})
                        # === 关键：读取 "K_factor" 变量 ===
                        factor_dict = param_map.get((comp_name, "K_factor"), {})

                        float_vals = []
                        for v in values:
                            try:
                                float_vals.append(float(v))
                            except ValueError:
                                float_vals.append(v)

                        # 完全复用 K 的逻辑进行乘法
                        for factor_index, factor_value in factor_dict.items():
                            target_indices = from_config.get(factor_index, [])
                            for idx in target_indices:
                                if 1 <= idx <= len(float_vals) and isinstance(float_vals[idx-1], (int, float)):
                                    float_vals[idx-1] = float_vals[idx-1] * factor_value

                        new_values = [str(v) for v in float_vals]
                        newline = f"{key}  = {' '.join(new_values)}\n"
                        new_lines.append(newline)
                        continue

                    # ---------- 4. 通用逻辑：其它参数保持原来的替换方式 ----------
                    for (comp, param), idx_dict in param_map.items():
                        if comp != comp_name:
                            continue
                        if stripped.startswith(param + " "):
                            parts = stripped.split("=", 1)
                            if len(parts) == 2:
                                key = parts[0].strip()
                                values = parts[1].strip().split()
                                for idx, new_val in idx_dict.items():
                                    if 1 <= idx <= len(values):
                                        values[idx-1] = str(new_val)
                                newline = f"{key} = {' '.join(values)}\n"
                                new_lines.append(newline)
                                break
                    else:
                        new_lines.append(line)
                    continue

                # 默认不在组件内
                new_lines.append(line)

            with open(self.input_file, "w") as f:
                f.writelines(new_lines)

        except Exception as e:
            sys.stderr.write(f"[WARNING] 替换 XML 参数失败: {e}\n")
            self.model_Failed = True

    # -------------------- 运行模型 --------------------
    def run_model(self):
        if self.model_Failed:
            return
        try:
            subprocess.run(["reta", "-i", self.input_file],
                           check=True,
                           cwd=os.path.dirname(self.input_file))
            self.model_Failed = False
        except subprocess.CalledProcessError as e:
            sys.stderr.write(f"[WARNING] 模型运行失败: {e}\n")
            self.model_Failed = True

    # -------------------- 解析 CSV --------------------
    def parse_csv(self, targets=None, combinations=None, default_time_point=None):
        self.output_params = {}

        # 模型失败直接生成 NaN
        if self.model_Failed:
            if targets:
                for col_name, time_points in targets.items():
                    for t in time_points:
                        key = f"{col_name.replace(':','_').replace(' ','')}_{int(t)}s"
                        self.output_params[key] = float('nan')
            if combinations:
                for combo_name, combo_def in combinations.items():
                    t_points = combo_def.get("time_points", [default_time_point])
                    for t in t_points:
                        key = f"{combo_name}_{int(t)}s"
                        self.output_params[key] = float('nan')
            return

        try:
            if not os.path.exists(self.csv_output):
                raise FileNotFoundError(f"CSV 文件不存在: {self.csv_output}")
            with open(self.csv_output, "r") as f:
                reader = csv.DictReader(f)
                data = list(reader)
                cols = [c.strip() for c in reader.fieldnames]

            # ----------------- 单列提取 -----------------
            if targets:
                for col_name, time_points in targets.items():
                    matched_col = next((c for c in cols if c.lower().replace(" ","").replace(":","") == col_name.lower().replace(" ","").replace(":","")), None)
                    for t in time_points:
                        key = f"{col_name.replace(':','_').replace(' ','')}_{int(t)}s"
                        val = float('nan')
                        if matched_col:
                            time_col = next((c for c in cols if c.lower()=="time"), None)
                            if time_col:
                                idx = min(range(len(data)), key=lambda i: abs(float(data[i][time_col])-t))
                                try:
                                    val = float(data[idx][matched_col])
                                except:
                                    val = float('nan')
                            else:
                                try:
                                    val = float(data[-1][matched_col])
                                except:
                                    val = float('nan')
                        self.output_params[key] = val

            # ----------------- 组合列 -----------------
            if combinations:
                for combo_name, combo_def in combinations.items():
                    cols_to_combine = combo_def.get("columns", [])
                    op = combo_def.get("operation","sum").lower()
                    t_points = combo_def.get("time_points", [default_time_point])

                    for t in t_points:
                        values = []
                        for col in cols_to_combine:
                            # 尝试从已提取列拿值
                            key_found = next((k for k in self.output_params if k.startswith(col.replace(':','_').replace(' ','')+'_')), None)
                            val = float('nan')
                            if key_found:
                                val = self.output_params[key_found]
                            else:
                                matched_col = next((c for c in cols if c.lower().replace(" ","").replace(":","") == col.lower().replace(" ","").replace(":","")), None)
                                if matched_col:
                                    try:
                                        time_col = next((c for c in cols if c.lower()=="time"), None)
                                        if time_col:
                                            idx = min(range(len(data)), key=lambda i: abs(float(data[i][time_col])-t))
                                            val = float(data[idx][matched_col])
                                        else:
                                            val = float(data[-1][matched_col])
                                    except:
                                        val = float('nan')
                            values.append(val)

                        # 执行组合运算
                        if op=="sum":
                            result = sum(values)
                        elif op=="diff":
                            result = values[0] - sum(values[1:])
                        elif op=="avg":
                            result = sum(values)/len(values)
                        else:
                            result = float('nan')
                        key = f"{combo_name}_{int(t)}s"
                        self.output_params[key] = result

        except Exception as e:
            sys.stderr.write(f"[WARNING] CSV 解析或组合计算失败: {e}\n")
            if targets:
                for col_name, time_points in targets.items():
                    for t in time_points:
                        key = f"{col_name.replace(':','_').replace(' ','')}_{int(t)}s"
                        self.output_params.setdefault(key, float('nan'))
            if combinations:
                for combo_name, combo_def in combinations.items():
                    t_points = combo_def.get("time_points", [default_time_point])
                    for t in t_points:
                        key = f"{combo_name}_{int(t)}s"
                        self.output_params.setdefault(key, float('nan'))

    # -------------------- 写结果 --------------------
    def write_results(self):
        try:
            os.makedirs(os.path.dirname(self.results_file) or ".", exist_ok=True)
            with open(self.results_file, "w") as f:
                if not self.output_params:
                    f.write("fail\n")
                    return False   #返回失败
                else:
                    values = list(self.output_params.values())
                    if any(str(v).lower() == "nan" for v in values):
                        f.write("fail" + " ".join(str(v) for v in values) + "\n")
                        return False   #返回失败
                    else:
                        f.write(" ".join(str(v) for v in values) + "\n")
                        return True    #返回成功
        except Exception as e:
            sys.stderr.write(f"[ERROR] 写结果文件失败: {e}\n")
            return False   #返回失败

    # -------------------- 主流程 --------------------
    def run(self):

        targets = {
            # "cooled_center:inlet:mass": [1800, 3600, 7200, 14400, 36000, 72000, 108000, 144000],
            # "cooled_1:inlet:mass": [1800, 3600, 7200, 14400, 36000, 72000, 108000, 144000],
            # "cooled_2:inlet:mass": [1800, 3600, 7200, 14400, 36000, 72000, 108000, 144000],
            # "cooled_3:inlet:mass": [1800, 3600, 7200, 14400, 36000, 72000, 108000, 144000],
            # "cooled_4:inlet:mass": [1800, 3600, 7200, 14400, 36000, 72000, 108000, 144000],
            # "cooled_5:inlet:mass": [1800, 3600, 7200, 14400, 36000, 72000, 108000, 144000],
            # "cooled_6:inlet:mass": [1800, 3600, 7200, 14400, 36000, 72000, 108000, 144000],
            # "cooled_7:inlet:mass": [1800, 3600, 7200, 14400, 36000, 72000, 108000, 144000],
            # "cooled_8:inlet:mass": [1800, 3600, 7200, 14400, 36000, 72000, 108000, 144000],
            # "cooled_9:inlet:mass": [1800, 3600, 7200, 14400, 36000, 72000, 108000, 144000],
            # "cooled_10:inlet:mass": [1800, 3600, 7200, 14400, 36000, 72000, 108000, 144000],
            # "cooled_11:inlet:mass": [1800, 3600, 7200, 14400, 36000, 72000, 108000, 144000],
            # "cooled_side:inlet:mass": [1800, 3600, 7200, 14400, 36000, 72000, 108000, 144000]
        }
        combinations = {
            "center_in_low": {
                "columns": ['ceram_center_in:Ts0','ceram_center_in:Ts10','ceram_center_in:Ts20','ceram_center_in:Ts30','ceram_center_in:Ts40','ceram_center_in:Ts50','ceram_center_in:Ts60','ceram_center_in:Ts70','ceram_center_in:Ts80','ceram_center_in:Ts90'],
                "operation": "avg",
                "time_points": [1800, 3600, 7200, 14400, 36000, 72000, 108000, 144000]
            },
            "center_in_middle": {
                "columns": ['ceram_center_in:Ts4','ceram_center_in:Ts14','ceram_center_in:Ts24','ceram_center_in:Ts34','ceram_center_in:Ts44','ceram_center_in:Ts54','ceram_center_in:Ts64','ceram_center_in:Ts74','ceram_center_in:Ts84','ceram_center_in:Ts94'],
                "operation": "avg",
                "time_points": [1800, 3600, 7200, 14400, 36000, 72000, 108000, 144000]
            },
            "center_in_up": {
                "columns": ['ceram_center_in:Ts8','ceram_center_in:Ts18','ceram_center_in:Ts28','ceram_center_in:Ts38','ceram_center_in:Ts48','ceram_center_in:Ts58','ceram_center_in:Ts68','ceram_center_in:Ts78','ceram_center_in:Ts88','ceram_center_in:Ts98'],
                "operation": "avg",
                "time_points": [1800, 3600, 7200, 14400, 36000, 72000, 108000, 144000]
            },
            "center_out_low": {
                "columns": ['ceram_center_out:Ts0','ceram_center_out:Ts10','ceram_center_out:Ts20','ceram_center_out:Ts30','ceram_center_out:Ts40','ceram_center_out:Ts50','ceram_center_out:Ts60','ceram_center_out:Ts70','ceram_center_out:Ts80','ceram_center_out:Ts90'],
                "operation": "avg",
                "time_points": [1800, 3600, 7200, 14400, 36000, 72000, 108000, 144000]
            },
            "center_out_middle": {
                "columns": ['ceram_center_out:Ts4','ceram_center_out:Ts14','ceram_center_out:Ts24','ceram_center_out:Ts34','ceram_center_out:Ts44','ceram_center_out:Ts54','ceram_center_out:Ts64','ceram_center_out:Ts74','ceram_center_out:Ts84','ceram_center_out:Ts94'],
                "operation": "avg",
                "time_points": [1800, 3600, 7200, 14400, 36000, 72000, 108000, 144000]
            },
            "center_out_up": {
                "columns": ['ceram_center_out:Ts8','ceram_center_out:Ts18','ceram_center_out:Ts28','ceram_center_out:Ts38','ceram_center_out:Ts48','ceram_center_out:Ts58','ceram_center_out:Ts68','ceram_center_out:Ts78','ceram_center_out:Ts88','ceram_center_out:Ts98'],
                "operation": "avg",
                "time_points": [1800, 3600, 7200, 14400, 36000, 72000, 108000, 144000]
            },
            "heat_inner_low": {
                "columns": ['ceram_1_in:Ts0','ceram_1_in:Ts10','ceram_1_in:Ts20','ceram_1_in:Ts30','ceram_1_in:Ts40','ceram_1_in:Ts50','ceram_1_in:Ts60','ceram_1_in:Ts70','ceram_1_in:Ts80','ceram_1_in:Ts90','ceram_2_in:Ts0','ceram_2_in:Ts10','ceram_2_in:Ts20','ceram_2_in:Ts30','ceram_2_in:Ts40','ceram_2_in:Ts50','ceram_2_in:Ts60','ceram_2_in:Ts70','ceram_2_in:Ts80','ceram_2_in:Ts90','ceram_3_in:Ts0','ceram_3_in:Ts10','ceram_3_in:Ts20','ceram_3_in:Ts30','ceram_3_in:Ts40','ceram_3_in:Ts50','ceram_3_in:Ts60','ceram_3_in:Ts70','ceram_3_in:Ts80','ceram_3_in:Ts90'],
                "operation": "avg",
                "time_points": [1800, 3600, 7200, 14400, 36000, 72000, 108000, 144000]
            },
            "heat_inner_middle": {
                "columns":              ['ceram_1_in:Ts4','ceram_1_in:Ts14','ceram_1_in:Ts24','ceram_1_in:Ts34','ceram_1_in:Ts44','ceram_1_in:Ts54','ceram_1_in:Ts64','ceram_1_in:Ts74','ceram_1_in:Ts84','ceram_1_in:Ts94','ceram_2_in:Ts4','ceram_2_in:Ts14','ceram_2_in:Ts24','ceram_2_in:Ts34','ceram_2_in:Ts44','ceram_2_in:Ts54','ceram_2_in:Ts64','ceram_2_in:Ts74','ceram_2_in:Ts84','ceram_2_in:Ts94','ceram_3_in:Ts4','ceram_3_in:Ts14','ceram_3_in:Ts24','ceram_3_in:Ts34','ceram_3_in:Ts44','ceram_3_in:Ts54','ceram_3_in:Ts64','ceram_3_in:Ts74','ceram_3_in:Ts84','ceram_3_in:Ts94'],
                "operation": "avg",
                "time_points": [1800, 3600, 7200, 14400, 36000, 72000, 108000, 144000]
            },
            "heat_inner_up": {
                "columns": ['ceram_1_in:Ts8','ceram_1_in:Ts18','ceram_1_in:Ts28','ceram_1_in:Ts38','ceram_1_in:Ts48','ceram_1_in:Ts58','ceram_1_in:Ts68','ceram_1_in:Ts78','ceram_1_in:Ts88','ceram_1_in:Ts98','ceram_2_in:Ts8','ceram_2_in:Ts18','ceram_2_in:Ts28','ceram_2_in:Ts38','ceram_2_in:Ts48','ceram_2_in:Ts58','ceram_2_in:Ts68','ceram_2_in:Ts78','ceram_2_in:Ts88','ceram_2_in:Ts98','ceram_3_in:Ts8','ceram_3_in:Ts18','ceram_3_in:Ts28','ceram_3_in:Ts38','ceram_3_in:Ts48','ceram_3_in:Ts58','ceram_3_in:Ts68','ceram_3_in:Ts78','ceram_3_in:Ts88','ceram_3_in:Ts98'],
                "operation": "avg",
                "time_points": [1800, 3600, 7200, 14400, 36000, 72000, 108000, 144000]
            },
            "heat_middle_low": {
                "columns": ['ceram_4_in:Ts0','ceram_4_in:Ts10','ceram_4_in:Ts20','ceram_4_in:Ts30','ceram_4_in:Ts40','ceram_4_in:Ts50','ceram_4_in:Ts60','ceram_4_in:Ts70','ceram_4_in:Ts80','ceram_4_in:Ts90','ceram_5_in:Ts0','ceram_5_in:Ts10','ceram_5_in:Ts20','ceram_5_in:Ts30','ceram_5_in:Ts40','ceram_5_in:Ts50','ceram_5_in:Ts60','ceram_5_in:Ts70','ceram_5_in:Ts80','ceram_5_in:Ts90','ceram_6_in:Ts0','ceram_6_in:Ts10','ceram_6_in:Ts20','ceram_6_in:Ts30','ceram_6_in:Ts40','ceram_6_in:Ts50','ceram_6_in:Ts60','ceram_6_in:Ts70','ceram_6_in:Ts80','ceram_6_in:Ts90','ceram_7_in:Ts0','ceram_7_in:Ts10','ceram_7_in:Ts20','ceram_7_in:Ts30','ceram_7_in:Ts40','ceram_7_in:Ts50','ceram_7_in:Ts60','ceram_7_in:Ts70','ceram_7_in:Ts80','ceram_7_in:Ts90'],
                "operation": "avg",
                "time_points": [1800, 3600, 7200, 14400, 36000, 72000, 108000, 144000]
            },
            "heat_middle_middle": {
                "columns": ['ceram_4_in:Ts4','ceram_4_in:Ts14','ceram_4_in:Ts24','ceram_4_in:Ts34','ceram_4_in:Ts44','ceram_4_in:Ts54','ceram_4_in:Ts64','ceram_4_in:Ts74','ceram_4_in:Ts84','ceram_4_in:Ts94','ceram_5_in:Ts4','ceram_5_in:Ts14','ceram_5_in:Ts24','ceram_5_in:Ts34','ceram_5_in:Ts44','ceram_5_in:Ts54','ceram_5_in:Ts64','ceram_5_in:Ts74','ceram_5_in:Ts84','ceram_5_in:Ts94','ceram_6_in:Ts4','ceram_6_in:Ts14','ceram_6_in:Ts24','ceram_6_in:Ts34','ceram_6_in:Ts44','ceram_6_in:Ts54','ceram_6_in:Ts64','ceram_6_in:Ts74','ceram_6_in:Ts84','ceram_6_in:Ts94','ceram_7_in:Ts4','ceram_7_in:Ts14','ceram_7_in:Ts24','ceram_7_in:Ts34','ceram_7_in:Ts44','ceram_7_in:Ts54','ceram_7_in:Ts64','ceram_7_in:Ts74','ceram_7_in:Ts84','ceram_7_in:Ts94'],
                "operation": "avg",
                "time_points": [1800, 3600, 7200, 14400, 36000, 72000, 108000, 144000]
            },
            "heat_middle_up": {
                "columns": ['ceram_4_in:Ts8','ceram_4_in:Ts18','ceram_4_in:Ts28','ceram_4_in:Ts38','ceram_4_in:Ts48','ceram_4_in:Ts58','ceram_4_in:Ts68','ceram_4_in:Ts78','ceram_4_in:Ts88','ceram_4_in:Ts98','ceram_5_in:Ts8','ceram_5_in:Ts18','ceram_5_in:Ts28','ceram_5_in:Ts38','ceram_5_in:Ts48','ceram_5_in:Ts58','ceram_5_in:Ts68','ceram_5_in:Ts78','ceram_5_in:Ts88','ceram_5_in:Ts98','ceram_6_in:Ts8','ceram_6_in:Ts18','ceram_6_in:Ts28','ceram_6_in:Ts38','ceram_6_in:Ts48','ceram_6_in:Ts58','ceram_6_in:Ts68','ceram_6_in:Ts78','ceram_6_in:Ts88','ceram_6_in:Ts98','ceram_7_in:Ts8','ceram_7_in:Ts18','ceram_7_in:Ts28','ceram_7_in:Ts38','ceram_7_in:Ts48','ceram_7_in:Ts58','ceram_7_in:Ts68','ceram_7_in:Ts78','ceram_7_in:Ts88','ceram_7_in:Ts98'],
                "operation": "avg",
                "time_points": [1800, 3600, 7200, 14400, 36000, 72000, 108000, 144000]
            },
            "heat_outer_low": {
                "columns": ['ceram_7_in:Ts0','ceram_7_in:Ts10','ceram_7_in:Ts20','ceram_7_in:Ts30','ceram_7_in:Ts40','ceram_7_in:Ts50','ceram_7_in:Ts60','ceram_7_in:Ts70','ceram_7_in:Ts80','ceram_7_in:Ts90','ceram_8_in:Ts0','ceram_8_in:Ts10','ceram_8_in:Ts20','ceram_8_in:Ts30','ceram_8_in:Ts40','ceram_8_in:Ts50','ceram_8_in:Ts60','ceram_8_in:Ts70','ceram_8_in:Ts80','ceram_8_in:Ts90','ceram_9_in:Ts0','ceram_9_in:Ts10','ceram_9_in:Ts20','ceram_9_in:Ts30','ceram_9_in:Ts40','ceram_9_in:Ts50','ceram_9_in:Ts60','ceram_9_in:Ts70','ceram_9_in:Ts80','ceram_9_in:Ts90','ceram_10_in:Ts0','ceram_10_in:Ts10','ceram_10_in:Ts20','ceram_10_in:Ts30','ceram_10_in:Ts40','ceram_10_in:Ts50','ceram_10_in:Ts60','ceram_10_in:Ts70','ceram_10_in:Ts80','ceram_10_in:Ts90'],
                "operation": "avg",
                "time_points": [1800, 3600, 7200, 14400, 36000, 72000, 108000, 144000]
            },
            "heat_outer_middle": {
                "columns": ['ceram_7_in:Ts4','ceram_7_in:Ts14','ceram_7_in:Ts24','ceram_7_in:Ts34','ceram_7_in:Ts44','ceram_7_in:Ts54','ceram_7_in:Ts64','ceram_7_in:Ts74','ceram_7_in:Ts84','ceram_7_in:Ts94','ceram_8_in:Ts4','ceram_8_in:Ts14','ceram_8_in:Ts24','ceram_8_in:Ts34','ceram_8_in:Ts44','ceram_8_in:Ts54','ceram_8_in:Ts64','ceram_8_in:Ts74','ceram_8_in:Ts84','ceram_8_in:Ts94','ceram_9_in:Ts4','ceram_9_in:Ts14','ceram_9_in:Ts24','ceram_9_in:Ts34','ceram_9_in:Ts44','ceram_9_in:Ts54','ceram_9_in:Ts64','ceram_9_in:Ts74','ceram_9_in:Ts84','ceram_9_in:Ts94','ceram_10_in:Ts4','ceram_10_in:Ts14','ceram_10_in:Ts24','ceram_10_in:Ts34','ceram_10_in:Ts44','ceram_10_in:Ts54','ceram_10_in:Ts64','ceram_10_in:Ts74','ceram_10_in:Ts84','ceram_10_in:Ts94'],
                "operation": "avg",
                "time_points": [1800, 3600, 7200, 14400, 36000, 72000, 108000, 144000]
            },
            "heat_outer_up": {
                "columns": ['ceram_7_in:Ts8','ceram_7_in:Ts18','ceram_7_in:Ts28','ceram_7_in:Ts38','ceram_7_in:Ts48','ceram_7_in:Ts58','ceram_7_in:Ts68','ceram_7_in:Ts78','ceram_7_in:Ts88','ceram_7_in:Ts98','ceram_8_in:Ts8','ceram_8_in:Ts18','ceram_8_in:Ts28','ceram_8_in:Ts38','ceram_8_in:Ts48','ceram_8_in:Ts58','ceram_8_in:Ts68','ceram_8_in:Ts78','ceram_8_in:Ts88','ceram_8_in:Ts98','ceram_9_in:Ts8','ceram_9_in:Ts18','ceram_9_in:Ts28','ceram_9_in:Ts38','ceram_9_in:Ts48','ceram_9_in:Ts58','ceram_9_in:Ts68','ceram_9_in:Ts78','ceram_9_in:Ts88','ceram_9_in:Ts98','ceram_10_in:Ts8','ceram_10_in:Ts18','ceram_10_in:Ts28','ceram_10_in:Ts38','ceram_10_in:Ts48','ceram_10_in:Ts58','ceram_10_in:Ts68','ceram_10_in:Ts78','ceram_10_in:Ts88','ceram_10_in:Ts98'],
                "operation": "avg",
                "time_points": [1800, 3600, 7200, 14400, 36000, 72000, 108000, 144000]
            },
            "side_in_low": {
                "columns": ['ceram_side_in:Ts0','ceram_side_in:Ts10','ceram_side_in:Ts20','ceram_side_in:Ts30','ceram_side_in:Ts40','ceram_side_in:Ts50','ceram_side_in:Ts60','ceram_side_in:Ts70','ceram_side_in:Ts80','ceram_side_in:Ts90'],
                "operation": "avg",
                "time_points": [1800, 3600, 7200, 14400, 36000, 72000, 108000, 144000]
            },
            "side_in_middle": {
                "columns": ['ceram_side_in:Ts4','ceram_side_in:Ts14','ceram_side_in:Ts24','ceram_side_in:Ts34','ceram_side_in:Ts44','ceram_side_in:Ts54','ceram_side_in:Ts64','ceram_side_in:Ts74','ceram_side_in:Ts84','ceram_side_in:Ts94'],
                "operation": "avg",
                "time_points": [1800, 3600, 7200, 14400, 36000, 72000, 108000, 144000]
            },
            "side_in_up": {
                "columns": ['ceram_side_in:Ts8','ceram_side_in:Ts18','ceram_side_in:Ts28','ceram_side_in:Ts38','ceram_side_in:Ts48','ceram_side_in:Ts58','ceram_side_in:Ts68','ceram_side_in:Ts78','ceram_side_in:Ts88','ceram_side_in:Ts98'],
                "operation": "avg",
                "time_points": [1800, 3600, 7200, 14400, 36000, 72000, 108000, 144000]
            },
            "side_out_low": {
                "columns": ['ceram_side_out:Ts0','ceram_side_out:Ts10','ceram_side_out:Ts20','ceram_side_out:Ts30','ceram_side_out:Ts40','ceram_side_out:Ts50','ceram_side_out:Ts60','ceram_side_out:Ts70','ceram_side_out:Ts80','ceram_side_out:Ts90'],
                "operation": "avg",
                "time_points": [1800, 3600, 7200, 14400, 36000, 72000, 108000, 144000]
            },
            "side_out_middle": {
                "columns": ['ceram_side_out:Ts4','ceram_side_out:Ts14','ceram_side_out:Ts24','ceram_side_out:Ts34','ceram_side_out:Ts44','ceram_side_out:Ts54','ceram_side_out:Ts64','ceram_side_out:Ts74','ceram_side_out:Ts84','ceram_side_out:Ts94'],
                "operation": "avg",
                "time_points": [1800, 3600, 7200, 14400, 36000, 72000, 108000, 144000]
            },
            "side_out_up": {
                "columns": ['ceram_side_out:Ts8','ceram_side_out:Ts18','ceram_side_out:Ts28','ceram_side_out:Ts38','ceram_side_out:Ts48','ceram_side_out:Ts58','ceram_side_out:Ts68','ceram_side_out:Ts78','ceram_side_out:Ts88','ceram_side_out:Ts98'],
                "operation": "avg",
                "time_points": [1800, 3600, 7200, 14400, 36000, 72000, 108000, 144000]
            },
            "permanent_low": {
                "columns": ['ceram_inf:Ts0','ceram_inf:Ts10','ceram_inf:Ts20','ceram_inf:Ts30','ceram_inf:Ts40','ceram_inf:Ts50','ceram_inf:Ts60','ceram_inf:Ts70','ceram_inf:Ts80','ceram_inf:Ts90'],
                "operation": "avg",
                "time_points": [1800, 3600, 7200, 14400, 36000, 72000, 108000, 144000]
            },
            "permanent_middle": {
                "columns": ['ceram_inf:Ts4','ceram_inf:Ts14','ceram_inf:Ts24','ceram_inf:Ts34','ceram_inf:Ts44','ceram_inf:Ts54','ceram_inf:Ts64','ceram_inf:Ts74','ceram_inf:Ts84','ceram_inf:Ts94'],
                "operation": "avg",
                "time_points": [1800, 3600, 7200, 14400, 36000, 72000, 108000, 144000]
            },
            "permanent_up": {
                "columns": ['ceram_inf:Ts8','ceram_inf:Ts18','ceram_inf:Ts28','ceram_inf:Ts38','ceram_inf:Ts48','ceram_inf:Ts58','ceram_inf:Ts68','ceram_inf:Ts78','ceram_inf:Ts88','ceram_inf:Ts98'],
                "operation": "avg",
                "time_points": [1800, 3600, 7200, 14400, 36000, 72000, 108000, 144000]
            },
            "Core_barrel_low": {
                "columns": ['core_barrel:Ts0','core_barrel:Ts10','core_barrel:Ts20','core_barrel:Ts30','core_barrel:Ts40','core_barrel:Ts50','core_barrel:Ts60','core_barrel:Ts70','core_barrel:Ts80','core_barrel:Ts90'],
                "operation": "avg",
                "time_points": [1800, 3600, 7200, 14400, 36000, 72000, 108000, 144000]
            },
            "Core_barrel_middle": {
                "columns": ['core_barrel:Ts4','core_barrel:Ts14','core_barrel:Ts24','core_barrel:Ts34','core_barrel:Ts44','core_barrel:Ts54','core_barrel:Ts64','core_barrel:Ts74','core_barrel:Ts84','core_barrel:Ts94'],
                "operation": "avg",
                "time_points": [1800, 3600, 7200, 14400, 36000, 72000, 108000, 144000]
            },
            "Core_barrel_up": {
                "columns": ['core_barrel:Ts8','core_barrel:Ts18','core_barrel:Ts28','core_barrel:Ts38','core_barrel:Ts48','core_barrel:Ts58','core_barrel:Ts68','core_barrel:Ts78','core_barrel:Ts88','core_barrel:Ts98'],
                "operation": "avg",
                "time_points": [1800, 3600, 7200, 14400, 36000, 72000, 108000, 144000]
            },
            "Vessel_low": {
                "columns": ['Vessel:Ts0','Vessel:Ts10','Vessel:Ts20','Vessel:Ts30','Vessel:Ts40','Vessel:Ts50','Vessel:Ts60','Vessel:Ts70','Vessel:Ts80','Vessel:Ts90'],
                "operation": "avg",
                "time_points": [1800, 3600, 7200, 14400, 36000, 72000, 108000, 144000]
            },
            "Vessel_middle": {
                "columns": ['Vessel:Ts4','Vessel:Ts14','Vessel:Ts24','Vessel:Ts34','Vessel:Ts44','Vessel:Ts54','Vessel:Ts64','Vessel:Ts74','Vessel:Ts84','Vessel:Ts94'],
                "operation": "avg",
                "time_points": [1800, 3600, 7200, 14400, 36000, 72000, 108000, 144000]
            },
            "Vessel_up": {
                "columns": ['Vessel:Ts8','Vessel:Ts18','Vessel:Ts28','Vessel:Ts38','Vessel:Ts48','Vessel:Ts58','Vessel:Ts68','Vessel:Ts78','Vessel:Ts88','Vessel:Ts98'],
                "operation": "avg",
                "time_points": [1800, 3600, 7200, 14400, 36000, 72000, 108000, 144000]
            }
        }
        try:
            self.read_params()
            self.replace_param()
            self.run_model()
            self.parse_csv(targets, combinations, default_time_point=36000)
            # 根据输出是否包含 fail 决定退出码
            ok = self.write_results()
            if ok and not self.model_Failed:
                print("Exit is 0")
                sys.exit(0)  
            else:
                print("Exit is 1")
                sys.exit(1)   
        except Exception as e:
            print("Exit is 2")
            sys.exit(2)  

if __name__ == "__main__":
    driver = HTGRDriver()
    driver.run()