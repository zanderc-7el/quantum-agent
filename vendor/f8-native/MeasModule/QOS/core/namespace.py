# Author: feihoo87  <xuhk@baqis.ac.cn>  2021/01/01

import pickle
import time
import weakref


class Named():
    def __init__(self, name, ns=None):
        self._name = name
        self.ns = ns if ns is not None else None

    @property
    def name(self):
        if self.ns is None or self.ns.name == "":
            return self._name
        else:
            return f"{self.ns.name}{self.ns.delimiter}{self._name}"


class _Namespace(Named):
    def __init__(self, name, ns=None, delimiter="::"):
        super().__init__(name, ns)
        self.delimiter = delimiter

    def __repr__(self):
        return f"Namespace('{self.name}')"


class Namespace(_Namespace):
    def __init__(self,
                 name,
                 ns=None,
                 redis=None,
                 delimiter="::",
                 prefix='qulab_namespace'):
        super().__init__(name, ns, delimiter=delimiter)
        self.redis = redis
        self.prefix = prefix

    def __str__(self):
        return str(self.snapshot())

    def __len__(self):
        ret = set()
        rkey = self._getRedisKey('')
        for key in self.db.scan_iter(f"{rkey}*"):
            names = key[len(rkey):].split(self.delimiter.encode())
            ret.add(names[0])
        return len(ret)

    @property
    def db(self):
        if self.redis is None:
            from qulab.storage import ForgetfulStorage
            self.redis = ForgetfulStorage()
        return self.redis

    def _getRedisKey(self, key):
        if self.name == "":
            key = f"{self.prefix}://{key}"
        else:
            key = f"{self.prefix}://{self.name}{self.delimiter}{key}"
        return key

    def _getValue(self, key):
        buf = self.db.get(self._getRedisKey(key))
        if buf is None:
            return None, 0
        else:
            value, ts = pickle.loads(buf)
            if isinstance(value, dict):
                return self._getNamespace(key), ts
            else:
                return value, ts

    def _setValue(self, key, value):
        key = self._getRedisKey(key)
        self.db.set(key, pickle.dumps((value, time.time())))

    def _getNamespace(self, key):
        return Namespace(key, ns=self, redis=self.db, delimiter=self.delimiter, prefix=self.prefix)

    def _setNamespace(self, key, name, value):
        self._getNamespace(key)[name] = value

    def _has_value(self, key):
        return (len(key.split(self.delimiter)) == 1
                and self.db.exists(self._getRedisKey(key)))

    def _has_namespace(self, key):
        key = self._getRedisKey(key)
        for k in self.db.scan_iter(f"{key}{self.delimiter}*"):
            return True
        else:
            return False

    def _delete_namespace(self, key):
        ns = self[key]
        for k in ns.keys():
            del ns[k]

    def get(self, key, default=None):
        try:
            value = self[key]
        except KeyError:
            value = default
        return value

    def set(self, key, value):
        self[key]=value

    def __getitem__(self, key):
        if self._has_value(key):
            value, ts = self._getValue(key)
            return value
        keys = key.split(self.delimiter, maxsplit=1)
        if len(keys) == 1:
            if self._has_namespace(key):
                return self._getNamespace(key)
            else:
                raise KeyError(f"Namespace('{self.name}') has no key '{key}'")
        else:
            return self[keys[0]][keys[1]]

    def __setitem__(self, key, value):
        del self[key]
        if isinstance(value, dict) and value:
            for k, v in value.items():
                self._setNamespace(key, k, v)
        elif isinstance(value, dict):
            self._setValue(key, {})
        elif isinstance(value, Namespace):
            # TODO
            self.__setitem__(key, value.snapshot())
        else:
            self._setValue(key, value)

    def __delitem__(self, key):
        if self._has_value(key):
            self.db.delete(self._getRedisKey(key))
        if self._has_namespace(key):
            self._delete_namespace(key)

    def __contains__(self, key):
        return self._has_value(key) or self._has_namespace(key)

    def keys(self):
        ret = set()
        rkey = self._getRedisKey('')
        for key in self.db.scan_iter(f"{rkey}*"):
            names = key[len(rkey):].split(self.delimiter.encode())
            if names[0] not in ret:
                yield names[0].decode()
            ret.add(names[0])

    def values(self):
        for key in self.keys():
            try:
                yield self[key]
            except KeyError:
                pass

    def items(self):
        for key in self.keys():
            try:
                yield key, self[key]
            except KeyError:
                pass

    def update(self, data):
        if isinstance(data, Namespace):
            data = data.snapshot()
        for key, value in data.items():
            self[key] = value

    def snapshot(self, with_timestamp=False):
        ret = {}
        for key in self.keys():
            try:
                value = self[key]
            except KeyError:
                continue
            if isinstance(value, Namespace):
                ret[key] = value.snapshot(with_timestamp)
            else:
                ret[key] = value
        return ret


if __name__ == "__main__":
    import redis

    r = redis.Redis(protocol=2)
    root = Namespace('', redis=r)

    root['x'] = 1
    root['y'] = 2
    root['z'] = {'a': 11, "b": 12}

    dct = root.snapshot()
