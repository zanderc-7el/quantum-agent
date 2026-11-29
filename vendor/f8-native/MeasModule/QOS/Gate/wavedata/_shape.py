# Author: lizhiyuan  <lizhiyuan@baqis.ac.cn>  2021/01/01

from . import _wd_func


def rising_tech(width=0, sRate=1e2, mode='DC-DC', pre_width=0, factor=1, handle={}):
    preshape_str, shape_str = mode.split('-')
    preshape = ShapeIndex(preshape_str)
    shape = ShapeIndex(shape_str)
    pre_wd = preshape(width=pre_width, sRate=sRate)
    wd = shape(width=width, sRate=sRate)*factor
    res_wd = pre_wd | wd
    return res_wd

def continue_reading(width=0, sRate=1e2, mode='DC-DC', pre_width=256e-9, factor=1,  tail_width=0.1e-06, repeat_num=3):
    preshape_str, shape_str = mode.split('-')
    preshape = ShapeIndex(preshape_str)
    shape = ShapeIndex(shape_str)
    pre_wd = preshape(width=pre_width, sRate=sRate)
    wd = shape(width=width, sRate=sRate)*factor
    tail_wd = shape(width=tail_width, sRate=sRate)*0
    # res_wd = pre_wd | wd | tail_wd | pre_wd | wd | tail_wd | pre_wd | wd | tail_wd | pre_wd | wd | tail_wd |pre_wd | wd | tail_wd |pre_wd | wd | tail_wd 
    # res_wd.plot()
    res_wd = list(res_wd.data)*repeat_num
    res_wd = _wd_func.Wavedata(data=res_wd, sRate=sRate)
    # print(res_wd.data.shape)
    return res_wd

def multi_rise(width=0, blank_width=0, sRate=1e2, mode='DC-DC', pre_width=0, factor=1, first_pre_width=0, first_width=0, first_gap=0):
    preshape_str, shape_str = mode.split('-')
    preshape = ShapeIndex(preshape_str)
    shape = ShapeIndex(shape_str)
    pre_wd = preshape(width=pre_width, sRate=sRate)
    wd = shape(width=width, sRate=sRate)*factor
    _res_wd = pre_wd | wd
    _res_blank = ShapeIndex('Blank')(width=(blank_width+first_gap), sRate=sRate)
    _res_firstwd = preshape(width=first_pre_width, sRate=sRate) | shape(width=first_width, sRate=sRate)*factor
    res_wd = _res_firstwd | _res_blank | _res_wd
    return res_wd

def two_rise(width=0, sRate=1e2, pre_width=0,factor=1,corr_delay=0, mode='DC-DC'):
    preshape_str, shape_str = mode.split('-')
    preshape = ShapeIndex(preshape_str)
    shape = ShapeIndex(shape_str)
    pre_wd = preshape(width=pre_width, sRate=sRate)*factor
    wd = shape(width=width, sRate=sRate)*factor
    _res_wd = pre_wd | wd
    _res_blank = ShapeIndex('Blank')(width=(corr_delay), sRate=sRate)
    _res_firstwd = preshape(width=pre_width, sRate=sRate) | shape(width=width, sRate=sRate)*factor
    res_wd = _res_firstwd | _res_blank | _res_wd
    return res_wd

CUSTOM_SHAPE = {
    'rising_tech': rising_tech,
    'continue_reading': continue_reading,
    'multi_rise':multi_rise,
    'two_rise':two_rise
    
}

def customShape(name, wdfunc):
    '''自定义Shape，添加到自定义索引字典
    Parameters:
        name: 自定义的包络名字
        wdfunc: 自定义的包络函数，函数返回Wavedata的实例
    '''
    CUSTOM_SHAPE.update({name: wdfunc})

def ShapeIndex(name):
    '''先从自定义形状里查询，然后到默认的_wd_func里查询，返回一个wdfunc'''
    if name in CUSTOM_SHAPE.keys():
        return CUSTOM_SHAPE[name]
    else:
        return getattr(_wd_func, name)
