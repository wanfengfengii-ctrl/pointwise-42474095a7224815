import argparse
import unittest

from tests.fixtures import ExhibitCase


class SeamScanRehearsal(ExhibitCase):
    def setup_scan(self):
        checklist = self.new_checklist()
        mounts = [self.install(checklist, i, name)["installation"]["mount_id"]
                  for i, name in enumerate(("clip-z", "clip-a"))]
        request = {"checklist_id": checklist["checklist_id"], "request_id": "open-scan"}
        opened = self.post("/seam-scans", **request)
        self.assertEqual(opened["mount_ids"], mounts)
        return checklist, mounts, request, opened

    def unclip_other_position(self):
        self.post("/materials", kind="piece", piece_id="C", color="blue", height_mm=8,
                  width_edge="hem", edges=[{"name": "hem", "length_mm": 8}])
        release = self.plan(piece_ids=("Z", "A", "C"), gap_mm=0)
        side = self.issue(release["layout_id"], "side-sheet")["checklist"]
        outside = self.install(side, 2, "clip-c")["installation"]
        self.remove(outside["mount_id"], "unclip-c")

    def test_unclip_during_scan(self):
        checklist, mounts, _, opened = self.setup_scan()
        path = "/seam-scans/" + opened["scan_id"]
        sign = {"checklist_id": checklist["checklist_id"], "operation_id": "sign",
                "scan_id": opened["scan_id"]}
        closeouts = "/checklists/" + sign["checklist_id"] + "/closeouts"
        self.assertEqual(self.get(path)["status"], "scanning")
        self.post("/handovers", status=202, **sign)
        self.assertEqual(self.get(closeouts)["closeouts"], [])
        self.post("/seam-scans", status=409, checklist_id=sign["checklist_id"],
                  request_id="second-scan")
        self.unclip_other_position()
        self.assertEqual(self.get(path)["status"], "scanning")
        if self.policy == "hold":
            self.remove(mounts[0], "unclip-z", status=409)
            self.assertEqual({m["mount_id"] for m in self.get("/frames/EXACT/mounts")["mounts"]},
                             set(mounts))
            expected = "valid"
        else:
            self.remove(mounts[0], "unclip-z")
            self.install(checklist, 0, "reclip-z")
            expected = "interrupted"
            self.assertEqual(self.get(path)["status"], expected)
        ended = self.post(path + "/end", request_id="end-scan", sample_id="scan-sample")
        self.assertEqual(ended["status"], expected)
        if expected == "valid":
            signed = self.post("/handovers", **sign)
            self.assertEqual([line["mount_id"] for line in signed["lines"]], mounts)
        else:
            self.post("/handovers", status=409, **sign)
            self.assertEqual(self.get(closeouts)["closeouts"], [])

    def test_valid_scan_delivered_after_unclip(self):
        checklist, mounts, request, opened = self.setup_scan()
        scan_id = opened["scan_id"]
        path = "/seam-scans/" + scan_id
        end = {"request_id": "end-scan", "sample_id": "sample-before-unclip"}
        finished = self.post(path + "/end", **end)
        self.assertEqual(finished["status"], "valid")
        self.remove(mounts[0], "unclip-z")
        other = self.issue(checklist["release_id"], "other")["checklist"]
        self.post("/handovers", status=409, operation_id="wrong-sheet",
                  checklist_id=other["checklist_id"], scan_id=scan_id)
        sign = {"checklist_id": checklist["checklist_id"], "operation_id": "sign-late",
                "scan_id": scan_id}
        signed = self.post("/handovers", **sign)
        self.assertEqual(signed["scan_id"], scan_id)
        self.assertEqual(signed["sample_id"], end["sample_id"])
        self.assertEqual([line["mount_id"] for line in signed["lines"]], mounts)
        new_z = self.install(checklist, 0, "reclip-z")["installation"]["mount_id"]
        self.restart()
        self.assertEqual(self.post("/seam-scans", **request), opened)
        self.post("/seam-scans", status=409, request_id=request["request_id"],
                  checklist_id=other["checklist_id"])
        self.assertEqual(self.post(path + "/end", **end), finished)
        self.post(path + "/end", status=409, request_id=end["request_id"], sample_id="changed")
        self.assertEqual(self.post("/handovers", **sign), signed)
        self.post("/handovers", status=409, checklist_id=sign["checklist_id"],
                  operation_id=sign["operation_id"])
        self.assertEqual(self.get("/handovers/" + signed["handover_id"]), signed)
        current = {m["piece_id"]: m["mount_id"] for m in self.get("/frames/EXACT/mounts")["mounts"]}
        self.assertEqual(current["Z"], new_z)
        self.assertNotEqual(current["Z"], mounts[0])
        expected = {"checklist_id": sign["checklist_id"], "handover_id": signed["handover_id"]}
        self.assertEqual(self.get("/checklists/" + sign["checklist_id"] + "/closeouts")["closeouts"],
                         [expected])


def main():
    parser = argparse.ArgumentParser(description="Run the seam scan HTTP rehearsal")
    parser.add_argument("policy", choices=("hold", "pass"))
    SeamScanRehearsal.policy = parser.parse_args().policy
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(SeamScanRehearsal)
    return 0 if unittest.TextTestRunner(verbosity=2).run(suite).wasSuccessful() else 1


if __name__ == "__main__":
    raise SystemExit(main())
