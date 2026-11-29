# Author: lizhiyuan  <lizhiyuan@baqis.ac.cn>  2020/01/01

import pickle
import io
import numpy as np

try:
    from qulab.storage.schema.record import Record as mongoRecord
    from qulab.storage.labber import save as labber_save
except:
    pass

from .utils import get_filepath, gen_fig

'''把redisRecord实例(rd)或者一个记录实例的字典(rddict)存为其他格式的后端集合，
需要实例或字典 rd_rddict 和模式 mode 两个参数，存储后返回存储路径或者数据库ID等唯一识别码'''


def npz(rd_rddict, mode=None, saved_time=None):
    '''npz 后端'''
    rddict = rd_rddict if isinstance(rd_rddict, dict) else rd_rddict.dict()
    path, fname_raw = get_filepath(rddict['name'], saved_time)
    fname = f"{fname_raw}.npz"
    file = path / fname

    args = rddict['data']
    if len(args) == 3:
        x, y, z = args
        kw = dict(x=x, y=y, z=z)
        np.savez_compressed(file, **kw)
    elif len(args) == 2:
        x, z = args
        kw = dict(x=x, z=z)
        np.savez_compressed(file, **kw)
    else:
        np.savez_compressed(file, *args)

    print(repr(str(file)))
    return file


def dat(rd_rddict, mode='qdat', saved_time=None):
    '''dat 后端
    mode 为文件后缀，可以为 dat/npz/.. 等任意后缀，默认qdat

    Note：保存的dat文件可以使用 np.load(file) 读取，返回数据字典
    '''
    rddict = rd_rddict if isinstance(rd_rddict, dict) else rd_rddict.dict()
    path, fname_raw = get_filepath(rddict['name'], saved_time)
    fname = f"{fname_raw}.{mode}"
    file = path / fname

    rddict['info']['file'] = repr(str(path / fname_raw))

    rddict_b = pickle.dumps(rddict)
    with open(file, 'wb') as f:
        f.write(rddict_b)

    print(repr(str(file)))
    return file


def json(rd_rddict, mode=None, saved_time=None):
    '''dat 后端
    mode 为文件后缀，可以为 dat/npz/.. 等任意后缀，默认qdat

    Note：保存的dat文件可以使用 np.load(file) 读取，返回数据字典
    '''
    rddict = rd_rddict if isinstance(rd_rddict, dict) else rd_rddict.dict()
    path, fname_raw = get_filepath(rddict['name'], saved_time)
    fname = f"{fname_raw}"
    file = path / fname

    from QOS.Chip.utils import cfgsave
    cfgsave(rddict, file)

    print(repr(str(file)))
    return file


def mongo(rd_rddict, mode=None, saved_time=None):
    '''mongoDB 后端'''
    rddict = rd_rddict if isinstance(rd_rddict, dict) else rd_rddict.dict()
    record = mongoRecord(title=rddict['name'],
                         config=rddict['config'],
                         setting=rddict['setting'],
                         tags=rddict['tags'])
    record.set_data(rddict['data'])
    fig, axs = gen_fig(rddict)
    buff = io.BytesIO()
    fig.savefig(buff, format='png')
    img = buff.getvalue()
    record.set_image(img)
    record.save()
    return str(record.id)


def fig(rd_rddict, mode='jpg', saved_time=None):
    '''一个保存成图片的后端
    Parameter:
        rd_rddict: 本模块中redisRecord的一个实例
        mode: 模式，这里是保存成图片的后缀名，为matplotlib支持的保存格式，比如: jpg,pdf,svg等
    Return:
        图片的保存路径
    '''
    rddict = rd_rddict if isinstance(
        rd_rddict, dict) else rd_rddict.plot_dict()
    path, fname_raw = get_filepath(rddict['name'], saved_time)
    fname = f"{fname_raw}.{mode}"
    file = path / fname

    rddict['info']['file'] = repr(str(path / fname_raw))

    fig, axs = gen_fig(rddict)
    fig.savefig(file)

    print(repr(str(file)))
    return file


def labber(rd_rddict, mode=None, saved_time=None):
    '''labber logviewer hdf5 后端'''
    rddict = rd_rddict if isinstance(rd_rddict, dict) else rd_rddict.dict()
    filepath = labber_save(rddict)
    return filepath


def notsave(rd_rddict, mode=None, saved_time=None):
    return None
