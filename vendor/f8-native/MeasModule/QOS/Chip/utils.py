# Author: lizhiyuan  <lizhiyuan@baqis.ac.cn>  2021/01/01

from contextlib import contextmanager
import numpy as np
import json
import functools
import copy
from datetime import datetime
import pandas as pd
from pathlib import Path
from IPython.display import clear_output

from QOS.core import ConsManager

def json_default(obj):
    if isinstance(obj, complex):
        return {'real': obj.real, 'imag': obj.imag}
    elif isinstance(obj, np.ndarray):
        return obj.tolist()
    return obj


def json_hook(dic):
    if 'imag' in dic.keys():
        return complex(dic['real'], dic['imag'])
    return dic


def get_dumps_func(backend='json', **kw):
    if backend in ['json']:
        default = dict(sort_keys=False, indent=2, default=json_default)
        default.update(**kw)
        return functools.partial(json.dumps, **default)
    else:
        raise Exception(f'{backend} is not support!')


def get_loads_func(backend='json', **kw):
    if backend in ['json']:
        return functools.partial(json.loads, object_hook=json_hook)
    else:
        raise Exception(f'{backend} is not support!')


def cfgload(fname='config', contrains=None, mode='json', **kw):
    file = f'{fname}.{mode}'
    loads_func = get_loads_func(mode, **kw)

    with open(file, 'r', encoding='utf8') as f:
        s = f.read()
    config = loads_func(s)

    if contrains is not None:
        if callable(contrains):
            _constrains = contrains(config)
        else:
            _constrains = contrains
        cfg = ConsManager(config, _constrains)
        config = cfg.todict()
    return config


def cfgsave(config, fname='config', contrains=None, mode='json', **kw):
    file = f'{fname}.{mode}'
    dumps_func = get_dumps_func(mode, **kw)

    if contrains is not None:
        if callable(contrains):
            _constrains = contrains(config)
        else:
            _constrains = contrains
        cfg = ConsManager(config, _constrains)
        config = cfg.todict()

    s = dumps_func(config)
    with open(file, 'w', encoding='utf8') as f:
        f.write(s)

@contextmanager
def cfgContext(fname='config', contrains=None, mode='json', **kw):
    config = cfgload(fname, contrains, mode, **kw)
    yield config
    cfgsave(config, fname, contrains, mode, **kw)

def create_files(chip, bus_num, q_num, device="zw"):

    cfg_file_name = 'config_%s.json'%chip
    filedict_file = 'filedict_%s.json'%chip
    para_file = 'para_%s.json'%chip

    current_directory = Path(__file__).parent
    if device == "zw":
        with open(current_directory / 'config_template_zw.json', 'r') as file:
            config = json.load(file)
    elif device =="cy4u":
        with open(current_directory / 'config_template_cy4u.json', 'r') as file:
            config = json.load(file)
    elif device =="ns":
        with open(current_directory / 'config_template_ns.json', 'r') as file:
            config = json.load(file)
    elif device =="zi":
        with open(current_directory / 'config_template_zi.json', 'r') as file:
            config = json.load(file)        
    with open(current_directory / 'para_template.json', 'r') as file:
        para = json.load(file)
    
    config['Chip']['name']=chip
    para['Chip']['name']=chip

    # # 检查ADC_Meas中已存在的BUS和Qubit
    # existing_b_keys = [key for key in config['ADC_Meas'] if key.startswith('B') and key != 'B1']
    # if existing_b_keys:
    #     user_input = input(f"Config文件的'ADC_Meas'字典中已存在以下B键: {', '.join(existing_b_keys)}. 输入'yyy'来覆盖已有的key，如果输入其他内容则报错并终止程序: ").strip().lower()
    #     if user_input != 'yyy':
    #         print("用户选择不覆盖模板中的BUS参数，重置程序已终止。")
    #         return
    # existing_q_keys = [key for key in config if key.startswith('Q') and key != 'Q1']
    # if existing_q_keys:
    #     user_input = input(f"config文件中已存在以下Qubit: {', '.join(existing_q_keys)}. 输入'yyy'来覆盖已有的key，如果输入其他内容则报错并终止程序: ").strip().lower()
    #     if user_input != 'yyy':
    #         print("用户选择不覆盖模板中的Qubit参数，重置程序已终止。")
    #         return

    # 给各个bus分配qubit
    qubits_per_bus = [0] * bus_num
    remainder = q_num % bus_num
    base_qubits = q_num // bus_num
    
    for i in range(bus_num):
        if i % 2 == 1:  # 优先分配偶数BUS
            qubits_per_bus[i] = base_qubits + (1 if remainder > 0 else 0)
            remainder -= 1
    for i in range(bus_num):
        if i % 2 == 0:  # 依次分配奇数BUS
            qubits_per_bus[i] = base_qubits + (1 if remainder > 0 else 0)
            remainder -= 1
    if q_num % bus_num !=0:
        print('预设各BUS上的比特数目为%s'%qubits_per_bus)
    assert sum(qubits_per_bus) == q_num, "Qubit分配出错，总数不匹配"

    # 复制 config['ADC_Meas']['B1']与para['B1'] bus_num 份
    adc_meas_b1 = config['ADC_Meas']['B1']
    config['ADC_Meas'].update({f'B{i+1}': copy.deepcopy(adc_meas_b1) for i in range(bus_num)})
    para_b1 = para['B1']
    para.update({f'B{i+1}': copy.deepcopy(para_b1) for i in range(bus_num)})

    # 复制 config['Q1'] 并根据qubits_per_bus生成新的Qubit
    q_template = config['Q1']
    new_qubits = {}
    current_qubit_index = 1
    for bus_index, qubit_count in enumerate(qubits_per_bus):
        for qubit_num in range(qubit_count):
            qubit_key = f'Q{current_qubit_index}'
            qubit_copy = copy.deepcopy(q_template)
            # 修改 ADC_PROB 为 'B' + (bus_index + 1) 转换为字符串
            qubit_copy['inst']['ADC_PROB'] = f'B{bus_index + 1}'
            new_qubits[qubit_key] = qubit_copy
            current_qubit_index += 1
    # 更新配置中的qubits部分
    config.update(new_qubits)

    # 复制 para['B1'] bus_num 份
    para_b1 = para['B1']
    para.update({f'B{i+1}': copy.deepcopy(para_b1) for i in range(bus_num)})
    # 复制 para['Q1'] q_num 份
    para_q1 = para['Q1']
    del para['Q1']
    para.update({f'Q{i+1}': copy.deepcopy(para_q1) for i in range(q_num)})

    # 保存更新后的配置文件
    with open(cfg_file_name, 'w') as config_file:
        json.dump(config, config_file, indent=4)
        print(datetime.now(), f"已创建 {cfg_file_name} ")

    # 生成para文件
    with open(para_file, 'w', encoding='utf-8') as para_data_file:
        json.dump(para, para_data_file, ensure_ascii=False, indent=4)
        print(datetime.now(), f"已创建 {para_file}")

    # 生成filedict文件
    with open(filedict_file, 'w', encoding='utf-8') as dict_file:
        json.dump({"chip": chip}, dict_file, ensure_ascii=False, indent=4)
        print(datetime.now(), f"已创建 {filedict_file}")






def channels_set(cfg_file, device="zw",B_list=[],Q_list=[]):

    with cfgContext(cfg_file) as config:
        if len(B_list)!=0:
        # 更新 BUS的通道配置
            if device == "zw":
                for Bn in B_list:
                    n_input = input(f"请输入{Bn}的测量通道编号: ")
                    if n_input == ' ':
                        print(f'已跳过{Bn}的测量通道')
                        continue
                    n = int(n_input)
                    config['ADC_Meas'][Bn]['inst']['ADCCh'] = f"ADC.CH{n}"
                    config['ADC_Meas'][Bn]['inst']['probChI'] = f"AWG.CH{n}"
                clear_output(wait=True)
                
                print("请检查BUS通道配置:")
                Bus_inst_data = {}
                for key, value in config['ADC_Meas'].items():
                    if key.startswith('B') and 'inst' in value:
                        Bus_inst_data[key] = value['inst']
                display( pd.DataFrame.from_dict(Bus_inst_data, orient='index') )
            elif device =="cy4u":
                for Bn in B_list:
                    n_input = input(f"请输入{Bn}的测量通道编号: ")
                    if n_input == ' ':
                        print(f'已跳过{Bn}的测量通道')
                        continue
                    n = int(n_input)
                    config['ADC_Meas'][Bn]['inst']['ADCCh'] = f"ADC.CH{n}"
                    config['ADC_Meas'][Bn]['inst']['probChI'] = f"AWG.CY_R{n}"
                clear_output(wait=True)
                
                print("请检查BUS通道配置:")
                Bus_inst_data = {}
                for key, value in config['ADC_Meas'].items():
                    if key.startswith('B') and 'inst' in value:
                        Bus_inst_data[key] = value['inst']
                display( pd.DataFrame.from_dict(Bus_inst_data, orient='index') )
            elif device =="ns":
                for Bn in B_list:
                    n_input = input(f"请输入{Bn}的测量通道编号: ")
                    if n_input == ' ':
                        print(f'已跳过{Bn}的测量通道')
                        continue
                    n = int(n_input)
                    config['ADC_Meas'][Bn]['inst']['ADCCh'] = f"ADC.CH{n}"
                    config['ADC_Meas'][Bn]['inst']['probChI'] = f"AWG.NS_R{n}"
                clear_output(wait=True)
                
                print("请检查BUS通道配置:")
                Bus_inst_data = {}
                for key, value in config['ADC_Meas'].items():
                    if key.startswith('B') and 'inst' in value:
                        Bus_inst_data[key] = value['inst']
                display( pd.DataFrame.from_dict(Bus_inst_data, orient='index') )
            elif device =="zi":
                for Bn in B_list:
                    n_input = input(f"请输入{Bn}的测量通道编号: ")
                    if n_input == ' ':
                        print(f'已跳过{Bn}的测量通道')
                        continue
                    n = int(n_input)
                    config['ADC_Meas'][Bn]['inst']['ADCCh'] = f"ADC.CH{n}"
                    config['ADC_Meas'][Bn]['inst']['probLoCh'] = f"ADC.CH{n}"
                    config['ADC_Meas'][Bn]['inst']['probChI'] = f"ADC.CH{n}"
                clear_output(wait=True)
                
                print("请检查BUS通道配置:")
                Bus_inst_data = {}
                for key, value in config['ADC_Meas'].items():
                    if key.startswith('B') and 'inst' in value:
                        Bus_inst_data[key] = value['inst']
                display( pd.DataFrame.from_dict(Bus_inst_data, orient='index') )                      

        if len(Q_list)!=0:
            # 更新 Qubit的通道配置
            if device == "zw":
                for Qn in Q_list:
                    i_input = input(f"请输入{Qn}的XY通道编号: ")
                    if i_input == ' ':
                        print(f'已跳过{Qn}的XY通道')
                        continue
                    i = int(i_input)
                    config[Qn]['inst']['xyGateChI'] = f"AWG.ZW_XY{i}"
                for Qn in Q_list:
                    j_input = input(f"请输入{Qn}的Z通道编号: ")
                    if j_input == ' ':
                        print(f'已跳过{Qn}的Z通道')
                        continue
                    j = int(j_input)
                    config[Qn]['inst']['fluxCH'] = f"AWG.ZW_Z{j}"
                    config[Qn]['inst']['zGateCh'] = f"AWG.ZW_Z{j}"
                clear_output(wait=True)

                print("\n请检查Qubit通道配置:")    
                Q_inst_data = {}
                for key, value in config.items():
                    if key.startswith('Q') and 'inst' in value:
                        Q_inst_data[key] = value['inst']
                display( pd.DataFrame.from_dict(Q_inst_data, orient='index') )
            elif device =="cy4u":
                for Qn in Q_list:
                    i_input = input(f"请输入{Qn}的XY通道编号: ")
                    if i_input == ' ':
                        print(f'已跳过{Qn}的XY通道')
                        continue
                    i = int(i_input)
                    config[Qn]['inst']['xyGateChI'] = f"AWG.CY_XY{i}"
                for Qn in Q_list:
                    j_input = input(f"请输入{Qn}的Z通道编号: ")
                    if j_input == ' ':
                        print(f'已跳过{Qn}的Z通道')
                        continue
                    j = int(j_input)
                    config[Qn]['inst']['fluxCH'] = f"AWG.CY_Z{j}"
                    config[Qn]['inst']['zGateCh'] = f"AWG.CY_Z{j}"
                clear_output(wait=True)

                print("\n请检查Qubit通道配置:")    
                Q_inst_data = {}
                for key, value in config.items():
                    if key.startswith('Q') and 'inst' in value:
                        Q_inst_data[key] = value['inst']
                display( pd.DataFrame.from_dict(Q_inst_data, orient='index') )
            elif device =="ns":
                for Qn in Q_list:
                    i_input = input(f"请输入{Qn}的XY通道编号: ")
                    if i_input == ' ':
                        print(f'已跳过{Qn}的XY通道')
                        continue
                    i = int(i_input)
                    config[Qn]['inst']['xyGateChI'] = f"AWG.NS_XY{i}"
                for Qn in Q_list:
                    j_input = input(f"请输入{Qn}的Z通道编号: ")
                    if j_input == ' ':
                        print(f'已跳过{Qn}的Z通道')
                        continue
                    j = int(j_input)
                    config[Qn]['inst']['fluxCH'] = f"AWG.NS_Z{j}"
                    config[Qn]['inst']['zGateCh'] = f"AWG.NS_Z{j}"
                clear_output(wait=True)

                print("\n请检查Qubit通道配置:")    
                Q_inst_data = {}
                for key, value in config.items():
                    if key.startswith('Q') and 'inst' in value:
                        Q_inst_data[key] = value['inst']
                display( pd.DataFrame.from_dict(Q_inst_data, orient='index') )
            elif device =="zi":
                for Qn in Q_list:
                    i_input = input(f"请输入{Qn}的XY通道编号: ")
                    if i_input == ' ':
                        print(f'已跳过{Qn}的XY通道')
                        continue
                    i = int(i_input)
                    config[Qn]['inst']['mwDrivSour'] = f"MW.ZI_MW{i}"
                    config[Qn]['inst']['xyGateChI'] = f"AWG.ZI_XY{i}"
                for Qn in Q_list:
                    j_input = input(f"请输入{Qn}的Z通道编号: ")
                    if j_input == ' ':
                        print(f'已跳过{Qn}的Z通道')
                        continue
                    j = int(j_input)
                    config[Qn]['inst']['fluxCH'] = f"AWG.ZI_Z{j}"
                    config[Qn]['inst']['zGateCh'] = f"AWG.ZI_Z{j}"
                clear_output(wait=True)

                print("\n请检查Qubit通道配置:")    
                Q_inst_data = {}
                for key, value in config.items():
                    if key.startswith('Q') and 'inst' in value:
                        Q_inst_data[key] = value['inst']
                display( pd.DataFrame.from_dict(Q_inst_data, orient='index') )
