from tests.fixtures import ExhibitCase


class HandoverTests(ExhibitCase):
    def test_missing_mount_blocks_handover(self):
        checklist = self.new_checklist()
        checklist_id = checklist['checklist_id']
        self.assertEqual(self.handover(checklist, status=409)['missing_pieces'], ['Z', 'A'])
        first = self.install(checklist, 0, 'mount-1')['installation']
        self.assertEqual(self.handover(checklist, status=409), {'error': 'missing_mounts', 'missing_pieces': ['A']})
        self.assertEqual(self.get(f'/checklists/{checklist_id}/closeouts')['closeouts'], [])
        self.assertEqual((self.count('handover_manifests'), self.count('handover_index')), (0, 0))
        second = self.install(checklist, 1, 'mount-2')['installation']
        manifest = self.handover(checklist, 'sign-2')
        self.assertEqual([line['mount_id'] for line in manifest['lines']], [first['mount_id'], second['mount_id']])
        self.assertEqual(manifest['release_id'], checklist['release_id'])
        self.assertEqual(manifest['frame_id'], 'EXACT')
        self.assertEqual(self.get(f'/checklists/{checklist_id}/closeouts')['closeouts'],
                         [{'checklist_id': checklist_id, 'handover_id': manifest['handover_id']}])

    def test_removed_piece_needs_new_current_evidence(self):
        checklist = self.new_checklist()
        old = self.install(checklist, 0, 'mount-1')['installation']
        other = self.install(checklist, 1, 'mount-2')['installation']
        self.remove(old['mount_id'], 'remove-1')
        self.assertEqual(self.handover(checklist, status=409)['missing_pieces'], ['Z'])
        self.assertEqual((self.count('handover_manifests'), self.count('checklist_closeouts')), (0, 0))
        new = self.install(checklist, 0, 'mount-3')['installation']
        manifest = self.handover(checklist, 'sign-2')
        self.assertEqual([line['mount_id'] for line in manifest['lines']], [new['mount_id'], other['mount_id']])
        self.assertEqual([line['mount_request_id'] for line in manifest['lines']], ['mount-3', 'mount-2'])

    def test_foreign_checklist_cannot_supply_evidence(self):
        checklist = self.new_checklist()
        foreign = self.issue(checklist['release_id'], 'issue-2')['checklist']
        self.install(foreign, 0, 'foreign-1')
        self.install(foreign, 1, 'foreign-2')
        self.assertEqual(self.handover(checklist, status=409)['missing_pieces'], ['Z', 'A'])
        self.assertEqual(self.count('checklist_closeouts'), 0)
        self.assertEqual(self.handover(foreign, 'sign-other')['checklist_id'], foreign['checklist_id'])

    def test_handover_survives_remount(self):
        checklist = self.new_checklist()
        first = self.install(checklist, 0, 'mount-1')['installation']
        self.install(checklist, 1, 'mount-2')
        manifest = self.handover(checklist)
        self.assertEqual(manifest['lines'][0]['mount_id'], first['mount_id'])
        self.remove(first['mount_id'], 'remove-1')
        new = self.install(checklist, 0, 'mount-3')['installation']
        self.restart()
        self.assertEqual(self.get(f"/handovers/{manifest['handover_id']}"), manifest)
        current = {item['piece_id']: item for item in self.get('/frames/EXACT/mounts')['mounts']}
        self.assertEqual(current['Z'], new)
        self.assertNotEqual(current['Z']['mount_id'], manifest['lines'][0]['mount_id'])

    def test_handover_replay_precedes_live_readiness(self):
        checklist = self.new_checklist()
        other = self.issue(checklist['release_id'], 'issue-2')['checklist']
        first = self.install(checklist, 0, 'mount-1')['installation']
        self.install(checklist, 1, 'mount-2')
        manifest = self.handover(checklist)
        self.remove(first['mount_id'], 'remove-1')
        self.restart()
        self.assertEqual(self.handover(checklist), manifest)
        self.assertEqual(self.handover(other, status=409)['error'], 'handover_request_changed')
        self.assertEqual(self.handover(checklist, 'sign-2', status=409)['missing_pieces'], ['Z'])
        self.assertEqual(self.issue(checklist['release_id'])['checklist'], checklist)
        self.assertEqual((self.count('handover_manifests'), self.count('checklist_closeouts')), (1, 1))

    def test_unknown_handover_preserves_archive(self):
        checklist = self.new_checklist()
        self.install(checklist, 0, 'mount-1')
        self.install(checklist, 1, 'mount-2')
        manifest = self.handover(checklist)
        self.assertEqual(self.get('/handovers/H-99', status=404)['error'], 'unknown_handover')
        self.assertEqual(self.get(f"/handovers/{manifest['handover_id']}"), manifest)
