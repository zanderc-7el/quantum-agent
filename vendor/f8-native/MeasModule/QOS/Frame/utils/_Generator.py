# Author: lizhiyuan  <lizhiyuan@baqis.ac.cn>  2021/01/01

from ._meas_utils import repeat_measure
from .._asyncMeasurement import asyncMeasurement
from .._optMeasurement import optMeasurement
from .._seqMeasurement import seqMeasurement

__all__ = [
    'MeasClassGenerator', 'ExperimentGenerator', 'directExperimentGenerator',
    'RepeatGenerator','OptGenerator'
]


def MeasClassGenerator(SetClass, GetClass, parent=None, mode='async'):
    mode_dict = {
        'async': asyncMeasurement,
        'opt': optMeasurement,
        'seq': seqMeasurement,
    }
    parent = mode_dict.get(mode, None) if parent is None else parent

    class MeasClass(parent):
        _set_class = SetClass
        _get_class = GetClass
    return MeasClass


def ExperimentGenerator(MeasClass):
    async def Experiment(sweep_config, sweep_setting, constrains=[], temp_backend='default',
                         config=None, setting=None, tags=None, Umanager=None, **kw):
        '''
        Args:
            sweep_config: sweep_setting里key和其对应的地址以及额外的其他参数，
                    比如，{
                        'name' : 'S21' ,

                        'Time': 'cfg.Q1.Gate.pi.width',
                        'Amplitude': 'st.amp',
                        'unit':{
                            'Time':'s',
                            'Amplitude':'V'
                        }
                    }
            sweep_setting: 
                比如，{
                    'Time': np.linspace(0,3,4),
                    'Amplitude': np.linspace(0,3,4),
                }
            constrains:
                约束列表，处理config和setting两个表中的参数约束，有约束表生成函数，也可以添加自定义的约束
            temp_backend:
                default/dict表示用字典作为内部参数缓存，reids表示用redis数据库做缓存
            config:
                全局的通用的芯片参数字典，格式参考config_templete
            setting:
                局域的个性的测量设置字典，跟具体的测量函数需求相关，也可以添加自定义的参数，比如下面是一个经常用到的模板，
                setting_template={
                    'readout_mode':'IQ',        # IQ or TraceIQ, SEQ_IQ
                    'shots_avg':False,
                    'preprocess_mode':None,     # None/original
                    /ref/cali
                    'singleShot_mode':None,     # None/circularRegion/linearSegmentation/circularGround
                    'populationConvert_mode':None, # None/original/matrixCali

                    'gateMap':{
                        'Q1': ['X','Y',],
                        'Q2': ['X','Y',],
                        'Q3': ['X','Y',],
                    }
                }
            tags:
                标签列表，便于记录的分类和查找，与实验过程无关
            Umanager:
                仪器的通用管理器，全局唯一
            kw:
                其他可选的参数

        Return:
            返回一条实验记录，包含所有测量的必要信息和存储文件的路径信息 
        '''
        rd = await MeasClass(constrains, temp_backend=temp_backend,
                             config=config, setting=setting, tags=tags, Umanager=Umanager).measure(sweep_config, sweep_setting, **kw)
        return rd
    return Experiment


def directExperimentGenerator(SetClass, GetClass, parent=None, mode='async'):
    return ExperimentGenerator(MeasClassGenerator(SetClass, GetClass, parent, mode))


def RepeatGenerator(meas, repeats=1e9, delta_time=240, wait=0, bar_mode='jupyter', **rd_kw):
    async def RepeatExperiment(*arg, **kw):
        '''doc of RepeatExperiment'''
        rd = await repeat_measure(meas, meas_arg=arg, meas_kw=kw, repeats=repeats, delta_time=delta_time, wait=wait, bar_mode=bar_mode, **rd_kw)
        return rd
    return RepeatExperiment

def OptGenerator(MeasClass):
    async def Experiment(opt_config, opt_list, constrains=[], temp_backend='default',
                         config=None, setting=None, tags=None, Umanager=None, **kw):

        rd = await MeasClass(constrains, temp_backend=temp_backend,
                             config=config, setting=setting, tags=tags, Umanager=Umanager).measure(opt_config,opt_list, **kw)
        return rd
    return Experiment
