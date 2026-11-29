# Author: lizhiyuan  <lizhiyuan@baqis.ac.cn>  2021/01/01

def Equal_to_each_other(key_list):
    '''产生一个约束列表：key_list中的每个元素互相相等'''
    constrains = []
    keyset = set(key_list)
    size = len(keyset)
    if size < 2:
        pass
    else:
        def func(v): return [v]*(size-1)
        for key in keyset:
            key_other = keyset - {key}
            deps = (key,)
            target = tuple(k_o for k_o in key_other)
            cons = (deps, func, target)
            constrains.append(cons)
    return constrains
