"""Protocol tests for /healthz, /v1/model/info, /v1/systemone, and /v1/calibrate."""

from __future__ import annotations

import unittest

from config import Config
from interfaces.http_app import DecisionModelApiDispatcher


class TestSystemOneDecisionApi(unittest.TestCase):
    def setUp(self) -> None:
        self.config = Config.from_env(overrides={"GEMINI_CALIBRATION_ENABLED": "false"})
        self.api = DecisionModelApiDispatcher(config=self.config)

    def test_healthz_and_model_info(self) -> None:
        code_h, headers_h, body_h = self.api.handle_http("GET", "/healthz")
        self.assertEqual(code_h, 200)
        self.assertEqual(body_h["status"], "ok")
        self.assertEqual(headers_h["Cache-Control"], "no-store, max-age=0")

        code_m, _, body_m = self.api.handle_http("GET", "/v1/model/info")
        self.assertEqual(code_m, 200)
        self.assertEqual(body_m["supported_cantons_count"], 26)
        self.assertEqual(body_m["conformal_calibration"]["alpha"], 0.05)

    def test_in_scope_counter_query_and_multilingual_followup_ranking(self) -> None:
        code_ok, _, body_ok = self.api.handle_http(
            "POST",
            "/v1/systemone",
            {
                "text": "68-jährige Person in Zürich fragt nach Gürtelrose, RSV und Grippe Impfung KLV 2027.",
                "language": "DE",
                "canton": "ZH",
                "age": 68,
                "red_flags": [],
            },
        )
        self.assertEqual(code_ok, 200)
        self.assertFalse(body_ok["abstain"])
        self.assertEqual(body_ok["verdict"], "proceed_to_rule_engine")
        self.assertTrue(body_ok["conformal"]["in_prediction_set"])
        doc_ids = {d["id"] for d in body_ok["referenced_documents"]}
        self.assertIn("D05", doc_ids)
        self.assertIn("T01", doc_ids)

        for lang in ("EN", "ES", "DE", "FR", "IT"):
            code_f, _, body_f = self.api.handle_http(
                "POST",
                "/v1/systemone",
                {"text": "Shingles and dTpa booster in pharmacy", "language": lang},
            )
            self.assertEqual(code_f, 200)
            self.assertFalse(body_f["abstain"])
            self.assertEqual(body_f["verdict"], "information_missing")
            questions = body_f["follow_up_questions"]
            self.assertGreaterEqual(len(questions), 3)
            self.assertEqual(questions[0]["field"], "age")
            self.assertEqual(questions[1]["field"], "canton")

    def test_red_flags_route_to_doctor_needed(self) -> None:
        code, _, body = self.api.handle_http(
            "POST",
            "/v1/systemone",
            {
                "text": "Patientin ist schwanger und fragt nach FSME Impfung in Bern.",
                "language": "DE",
                "canton": "BE",
                "age": 31,
                "red_flags": ["pregnancy"],
            },
        )
        self.assertEqual(code, 200)
        self.assertFalse(body["abstain"])
        self.assertEqual(body["verdict"], "doctor_needed")
        self.assertIn("pregnancy", body["active_red_flags"])

    def test_abstains_with_official_links_for_out_of_scope_smpc_and_contradictory_booklets(self) -> None:
        # 1) Out-of-scope travel vaccine -> L01 Infovac + L03 BAG + Cantonal Office
        code_travel, _, body_travel = self.api.handle_http(
            "POST",
            "/v1/systemone",
            {
                "text": "Can we administer Yellow Fever and Rabies travel vaccines in Geneva?",
                "language": "EN",
                "canton": "GE",
                "age": 34,
            },
        )
        self.assertEqual(code_travel, 200)
        self.assertTrue(body_travel["abstain"])
        self.assertEqual(body_travel["verdict"], "i_dont_know")
        travel_link_ids = [lnk["id"] for lnk in body_travel["verification_links"]]
        self.assertIn("L01", travel_link_ids)
        self.assertIn("L03", travel_link_ids)
        self.assertIn("CANTONAL_OFFICE", travel_link_ids)

        # 2) Brand-specific SmPC / cold-chain query -> L02 Swissmedicinfo first
        code_smpc, _, body_smpc = self.api.handle_http(
            "POST",
            "/v1/systemone",
            {
                "text": "What are the exact excipients and cold chain storage temperature in the Shingrix SmPC?",
                "language": "EN",
            },
        )
        self.assertEqual(code_smpc, 200)
        self.assertTrue(body_smpc["abstain"])
        self.assertEqual(body_smpc["verdict"], "i_dont_know")
        self.assertEqual(body_smpc["verification_links"][0]["id"], "L02")

        # 3) Contradictory / unreadable booklet -> abstain + L03, L04, L01
        code_bk, _, body_bk = self.api.handle_http(
            "POST",
            "/v1/systemone",
            {
                "text": "Bitte Impfausweis prüfen.",
                "language": "DE",
                "canton": "ZH",
                "age": 42,
                "extracted_doses": [
                    {"vaccine": "Boostrix", "date": "12.04.2019", "confidence": 0.32, "unreadable": True}
                ],
            },
        )
        self.assertEqual(code_bk, 200)
        self.assertTrue(body_bk["abstain"])
        self.assertEqual(body_bk["verdict"], "i_dont_know")
        bk_links = {lnk["id"] for lnk in body_bk["verification_links"]}
        self.assertTrue({"L01", "L03", "L04"}.issubset(bk_links))

    def test_calibrate_endpoint_computes_empirical_coverage_report(self) -> None:
        code, _, report = self.api.handle_http(
            "POST",
            "/v1/calibrate",
            {"alpha": 0.05, "apply": True},
        )
        self.assertEqual(code, 200)
        self.assertEqual(report["n_calibration"], 40)
        self.assertGreaterEqual(report["empirical_coverage"], 0.95)
        self.assertEqual(report["ood_abstention_rate"], 1.0)
