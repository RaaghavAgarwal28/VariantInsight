"""Unit tests for consequence annotation and Ensembl VEP client."""

import os
import tempfile
import pytest
from unittest.mock import MagicMock, patch
from variant_insight.models import Variant
from variant_insight.vep import ConsequenceAnnotator, classify_impact


def test_classify_impact():
    assert classify_impact("stop_gained") == "HIGH"
    assert classify_impact("frameshift_variant") == "HIGH"
    assert classify_impact("splice_donor_variant") == "HIGH"
    assert classify_impact("missense_variant") == "MODERATE"
    assert classify_impact("inframe_deletion") == "MODERATE"
    assert classify_impact("synonymous_variant") == "LOW"
    assert classify_impact("intron_variant") == "MODIFIER"


def test_consequence_from_vcf_ann():
    with tempfile.TemporaryDirectory() as tmp_dir:
        annotator = ConsequenceAnnotator(cache_dir=tmp_dir)

        var = Variant(
            chrom="17",
            pos=43045705,
            ref="G",
            alt="A",
            gene="BRCA1",
            ann=[
                {
                    "Annotation": "missense_variant",
                    "Annotation_Impact": "MODERATE",
                    "Gene_Name": "BRCA1",
                    "HGVS.p": "p.Cys61Gly",
                    "HGVS.c": "c.181T>G",
                    "Feature_ID": "ENST00000357654",
                }
            ]
        )

        res = annotator.annotate(var)
        assert res.consequence == "missense_variant"
        assert res.impact == "MODERATE"
        assert res.gene == "BRCA1"
        assert res.amino_acid_change == "p.Cys61Gly"
        assert res.source == "VCF_ANN"

        annotator.close()


def test_consequence_ensembl_vep_fallback_mock():
    with tempfile.TemporaryDirectory() as tmp_dir:
        annotator = ConsequenceAnnotator(cache_dir=tmp_dir)

        var = Variant(
            chrom="13",
            pos=32315474,
            ref="G",
            alt="A",
            gene=None,
        )

        mock_vep_response = [
            {
                "most_severe_consequence": "stop_gained",
                "transcript_consequences": [
                    {
                        "gene_symbol": "BRCA2",
                        "hgvsp": "p.Ala938Ter",
                        "hgvsc": "c.2812C>T",
                        "transcript_id": "ENST00000380152",
                        "canonical": 1,
                    }
                ]
            }
        ]

        with patch("requests.get") as mock_get:
            mock_resp = MagicMock()
            mock_resp.status_code = 200
            mock_resp.json.return_value = mock_vep_response
            mock_get.return_value = mock_resp

            res = annotator.annotate(var)
            assert res.consequence == "stop_gained"
            assert res.impact == "HIGH"
            assert res.gene == "BRCA2"
            assert res.amino_acid_change == "p.Ala938Ter"
            assert res.source == "ENSEMBL_VEP"

            # Cache check
            mock_get.reset_mock()
            cached_res = annotator.annotate(var)
            assert "cached" in cached_res.source
            mock_get.assert_not_called()

        annotator.close()
