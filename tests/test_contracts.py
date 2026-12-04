import json
import unittest

from common import EXAMPLE
from quality_hub.contracts import DomainError, inspection_record, MAX_IMPORT


def fixture():
    return json.loads(EXAMPLE)


def validate(value):
    return inspection_record(json.dumps(value).encode())


class InspectionContractTests(unittest.TestCase):
    def test_actual_public_example(self):
        p,canonical,digest=inspection_record(EXAMPLE)
        self.assertEqual(p["flagged_pixels"],166)
        self.assertEqual(len(digest),64)
        self.assertEqual(json.loads(canonical),p)

    def test_normalizes_numeric_and_key_order(self):
        p=fixture()
        p["settings"]["threshold"]=8.0
        p["regions"][0]["peak_residual"]=49.0
        self.assertEqual(validate(p)[2],inspection_record(EXAMPLE)[2])

    def test_wrong_schema_and_extra_fields(self):
        for changed in ({"schema_version":True},{"schema_version":2},{"extra":"no"}):
            with self.subTest(changed=changed),self.assertRaises(DomainError):
                validate({**fixture(),**changed})

    def test_malformed_duplicate_and_nonfinite_json(self):
        for raw in (b'{',b'{"x":1,"x":2}',b'{"x":NaN}',b'{"x":Infinity}',bytes([255]),b'[]',b' '* (MAX_IMPORT+1)):
            with self.subTest(raw=raw[:12]),self.assertRaises(DomainError):
                inspection_record(raw)

    def test_huge_integer_json_is_rejected(self):
        with self.assertRaises(DomainError):
            inspection_record(b'{"x":'+b'9'*5000+b'}')

    def test_shape_and_threshold_bounds(self):
        for change in ({"shape_hw":[True,216]},{"shape_hw":[10000,10000]},
                       {"shape_hw":[47,216]},{"settings":{"method":"wrong","threshold":8,"min_area":12}},
                       {"settings":{"method":"local","threshold":False,"min_area":12}},
                       {"settings":{"method":"local","threshold":8,"min_area":0}}):
            with self.subTest(change=change),self.assertRaises(DomainError):
                validate({**fixture(),**change})

    def test_invalid_digest_or_evidence_scope(self):
        for change in ({"image_sha256":"not-a-digest"},{"evidence_scope":"automatic accept"}):
            with self.subTest(change=change),self.assertRaises(DomainError):
                validate({**fixture(),**change})

    def test_bad_bbox_and_area(self):
        for change in ({"bbox_xyxy":[0,0,217,88]},{"bbox_xyxy":[3,4,3,7]},
                       {"bbox_xyxy":[True,0,20,20]},{"area_px":100000},
                       {"area_px":1},{"peak_residual":3},{"peak_residual":True}):
            p=fixture()
            p["regions"][0].update(change)
            with self.subTest(change=change),self.assertRaises(DomainError):
                validate(p)

    def test_duplicate_region_and_wrong_total(self):
        p=fixture()
        p["regions"].append(p["regions"][0].copy())
        p["flagged_pixels"]=332
        with self.assertRaises(DomainError):
            validate(p)
        with self.assertRaises(DomainError):
            validate({**fixture(),"flagged_pixels":167})

    def test_review_flag_must_match(self):
        for flag in (False,1,"true"):
            with self.subTest(flag=flag),self.assertRaises(DomainError):
                validate({**fixture(),"operator_review_required":flag})

    def test_uninspectable_valid(self):
        p={**fixture(),"status":"uninspectable","quality_reason":"excessive_clipping",
           "regions":[],"flagged_pixels":0}
        self.assertEqual(validate(p)[0]["status"],"uninspectable")

    def test_uninspectable_malformed(self):
        for change in ({"status":"uninspectable","quality_reason":"excessive_clipping"},
                       {"status":"uninspectable","quality_reason":"unknown","regions":[],"flagged_pixels":0},
                       {"quality_reason":"excessive_clipping"}):
            with self.subTest(change=change),self.assertRaises(DomainError):
                validate({**fixture(),**change})

    def test_no_anomaly_not_incident(self):
        p={**fixture(),"status":"no_anomaly_flagged","operator_review_required":False,
           "regions":[],"flagged_pixels":0}
        with self.assertRaisesRegex(DomainError,"No review flag"):
            validate(p)
