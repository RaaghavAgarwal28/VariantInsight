"""Unit tests for gnomAD API client and caching."""

import os
import tempfile
import pytest
from unittest.mock import MagicMock, patch
from variant_insight.gnomad import GnomadClient, GnomadFrequencyResult


def test_gnomad_cache_hit():
    with tempfile.TemporaryDirectory() as tmp_dir:
        client = GnomadClient(cache_dir=tmp_dir)

        # Pre-seed cache
        res_to_cache = GnomadFrequencyResult(
            variant_id="17-43045705-G-A",
            af=0.000035,
            ac=5,
            an=140000,
            homozygote_count=0,
            dataset="gnomad_r4",
            found=True,
            source="network"
        )
        client._save_to_cache(res_to_cache)

        # Retrieve
        res = client.get_frequency("chr17", 43045705, "G", "A")
        assert res.found is True
        assert res.af == 0.000035
        assert res.source == "cache"
        assert res.ac == 5

        client.close()


def test_gnomad_network_mock_success():
    with tempfile.TemporaryDirectory() as tmp_dir:
        client = GnomadClient(cache_dir=tmp_dir)

        mock_payload = {
            "data": {
                "variant": {
                    "variant_id": "13-32315474-G-A",
                    "chrom": "13",
                    "pos": 32315474,
                    "ref": "G",
                    "alt": "A",
                    "genome": {
                        "ac": 2,
                        "an": 150000,
                        "af": 0.0000133,
                        "homozygote_count": 0,
                    },
                    "exome": None,
                }
            }
        }

        with patch("requests.post") as mock_post:
            mock_resp = MagicMock()
            mock_resp.status_code = 200
            mock_resp.json.return_value = mock_payload
            mock_post.return_value = mock_resp

            res = client.get_frequency("13", 32315474, "G", "A")
            assert res.found is True
            assert res.af == pytest.approx(0.0000133)
            assert res.ac == 2

            # Subsequent call should hit cache without network
            mock_post.reset_mock()
            cached_res = client.get_frequency("13", 32315474, "G", "A")
            assert cached_res.source == "cache"
            mock_post.assert_not_called()

        client.close()


def test_gnomad_network_failure_resilience():
    with tempfile.TemporaryDirectory() as tmp_dir:
        client = GnomadClient(cache_dir=tmp_dir)

        with patch("requests.post", side_effect=Exception("Connection timeout")):
            # Should NOT raise exception, returns unknown frequency gracefully
            res = client.get_frequency("1", 12345, "A", "G")
            assert res.af is None
            assert res.found is False
            assert res.source == "error_fallback"

        client.close()
