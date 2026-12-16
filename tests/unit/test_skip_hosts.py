# pylint: disable=missing-class-docstring,invalid-name,unused-argument

"""SEARXNG_SKIP_HOSTS matching and skip behaviour in searx/search/processors/online.py."""

import os
import unittest
from unittest.mock import patch

import searx.network
from searx import engines
from searx.results import ResultContainer
from searx.search.models import EngineRef, SearchQuery
from searx.search.processors import online
from searx.search.processors.online import SearxEngineSkippedException, skipped_pattern
from tests import SearxTestCase


def _with_env(value):
    return patch.dict(os.environ, {"SEARXNG_SKIP_HOSTS": value}, clear=False)


class SkipHostsTests(unittest.TestCase):
    def test_a_bare_domain_matches_the_host_and_its_subdomains(self):
        with _with_env("rdf-przegladarka.ms.gov.pl"):
            self.assertEqual(skipped_pattern("rdf-przegladarka.ms.gov.pl"), "rdf-przegladarka.ms.gov.pl")
            self.assertEqual(skipped_pattern("www.rdf-przegladarka.ms.gov.pl"), "rdf-przegladarka.ms.gov.pl")
            self.assertIsNone(skipped_pattern("other.ms.gov.pl"))

    def test_a_glob_covers_every_host_under_the_pattern(self):
        with _with_env("stooq.*,mojeek.*"):
            for host in ("stooq.com", "stooq.pl", "www.stooq.pl", "mojeek.com"):
                self.assertIsNotNone(skipped_pattern(host), host)
            self.assertIsNone(skipped_pattern("gpw.pl"))

    def test_an_empty_list_skips_nothing(self):
        with _with_env(""):
            self.assertIsNone(skipped_pattern("stooq.com"))

    def test_case_and_trailing_dots_are_ignored(self):
        with _with_env("stooq.com"):
            self.assertEqual(skipped_pattern("STOOQ.COM."), "stooq.com")

    def test_the_exception_carries_the_pattern(self):
        exc = SearxEngineSkippedException("stooq.*")
        self.assertEqual(exc.pattern, "stooq.*")
        self.assertEqual(str(exc), "stooq.*")


class SkipProcessorTests(SearxTestCase):
    def test_a_skipped_host_sends_no_request_and_reports_success(self):
        engine = engines.engines["dummy engine"]
        processor = online.OnlineProcessor(engine)
        processor.init_network_in_thread = lambda *args, **kwargs: None

        def fake_request(query, params):
            params["url"] = "https://stooq.com/search/?q=orlen&type=nws&l=1"

        def no_network(*args, **kwargs):
            raise AssertionError("a skipped host must not be called")

        params = processor.get_params(
            SearchQuery("orlen", [EngineRef("dummy engine", "general")], "all", 0, 1, None, None, None),
            "general",
        )
        self.assertIsNotNone(params)
        assert params is not None
        container = ResultContainer()
        setattr(engine, "request", fake_request)
        try:
            with (
                _with_env("stooq.*"),
                patch.object(searx.network, "get", no_network),
                patch.object(searx.network, "post", no_network),
            ):
                processor.search("orlen", params, container, 0.0, 5.0)
        finally:
            engine.__dict__.pop("request", None)  # pyright: ignore[reportAttributeAccessIssue]

        entries = [(e.engine, e.error_type, e.suspended) for e in container.unresponsive_engines]
        self.assertIn(("dummy engine", "skipped: stooq.*", False), entries)


if __name__ == "__main__":
    unittest.main()
