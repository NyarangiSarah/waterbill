"""
Implementation of a simple data cache
"""
from views import cache


class SimpleDataCache:
    """
    Implementation of a simple data cache
    """

    def __init__(self):
        """
        Implementation of a simple data cache
        """
        self.data = {
            'branches': {},
            'members': {},
            'groups': {},
            'receipts': {},
            'users': {},
        }

    @cache.memoize(timeout=300)
    def cache_model(self, key: str, item):
        """
        Cache data for a given key

        Args:
            key (str): The key to cache the data under
            item (any): The item to check in cache, type db.Model

        Returns:
            None
        """
        data_group = self.data.get(key)
        if not data_group:
            data_group = {}
        if item.id not in data_group:
            data_group[item.id] = item
            self.data[key] = data_group
            return item.serialize()
        return data_group[item.id].serialize()
