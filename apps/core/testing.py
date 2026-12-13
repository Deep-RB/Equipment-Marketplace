"""The test runner: like Django's, and every test also starts with an empty cache, the way it
starts with an empty database, so login and rate-limit counts never leak from one test to the next."""
import unittest

from django.core.cache import caches
from django.test.runner import DiscoverRunner


class Runner(DiscoverRunner):
    def get_resultclass(self):
        base = super().get_resultclass() or unittest.TextTestResult

        class FreshCacheResult(base):
            def startTest(self, test):
                for cache in caches.all():
                    cache.clear()
                super().startTest(test)

        return FreshCacheResult
