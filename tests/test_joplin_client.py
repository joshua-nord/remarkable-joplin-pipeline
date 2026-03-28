from __future__ import annotations

import unittest
from unittest.mock import Mock

from importer.exceptions import JoplinApiError
from joplin.client import JoplinClient


class JoplinClientTests(unittest.TestCase):
    def test_decode_json_response_allows_empty_body(self) -> None:
        response = Mock()
        response.content = b""
        response.text = ""

        self.assertEqual(JoplinClient._decode_json_response(response), {})

    def test_decode_json_response_raises_on_invalid_json(self) -> None:
        response = Mock()
        response.content = b"not-json"
        response.text = "not-json"
        response.json.side_effect = ValueError("bad json")

        with self.assertRaises(JoplinApiError):
            JoplinClient._decode_json_response(response)
