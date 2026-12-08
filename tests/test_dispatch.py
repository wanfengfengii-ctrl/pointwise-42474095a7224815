from tests.fixtures import ExhibitCase


class DispatchTests(ExhibitCase):
    def test_draft_cannot_be_issued(self):
        draft = self.plan(freeze=False)
        failure = self.issue(draft['layout_id'], status=409)
        self.assertEqual(failure['error'], 'layout_not_frozen')
        self.assertEqual((self.count('checklists'), self.count('issue_receipts')), (0, 0))
        self.assertEqual(self.issue('R-99', status=404)['error'], 'unknown_layout')
        frozen = self.plan()
        issued = self.issue(frozen['layout_id'])
        self.assertEqual(issued['receipt']['release_id'], frozen['layout_id'])
        self.assertEqual(issued['receipt']['checklist_id'], issued['checklist']['checklist_id'])

    def test_issued_version_and_clamp_order(self):
        draft = self.plan(freeze=False)
        self.issue(draft['layout_id'], status=409)
        first = self.plan(faces=('front', 'back'))
        latest = self.plan(piece_ids=('A', 'Z'))
        old = self.issue(first['layout_id'])['checklist']
        new = self.issue(latest['layout_id'], 'issue-2')['checklist']
        self.assertEqual(old['release_id'], first['layout_id'])
        self.assertEqual(new['release_id'], latest['layout_id'])
        self.assertEqual(old['lines'], [
            {'piece_id': 'Z', 'clamp_id': 'rail-9', 'target_face': 'front', 'start_mm': 0, 'end_mm': 80},
            {'piece_id': 'A', 'clamp_id': 'rail-2', 'target_face': 'back', 'start_mm': 90, 'end_mm': 190},
        ])
        self.assertEqual(new['lines'][0],
                         {'piece_id': 'A', 'clamp_id': 'rail-9', 'target_face': 'front',
                          'start_mm': 0, 'end_mm': 100})
        self.assertEqual(self.get(f"/checklists/{old['checklist_id']}"), old)

    def test_issue_replay(self):
        first = self.plan()['layout_id']
        latest = self.plan(piece_ids=('A',))['layout_id']
        receipt = self.issue(first)
        self.assertEqual(self.issue(first, claimant=' Lin '), receipt)
        self.assertEqual(self.issue(first, claimant='Chen', status=409)['error'], 'issue_request_changed')
        self.assertEqual(self.issue(latest, status=409)['error'], 'issue_request_changed')
        self.assertEqual((self.count('checklists'), self.count('issue_receipts')), (1, 1))
