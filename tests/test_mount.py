from tests.fixtures import ExhibitCase


class MountTests(ExhibitCase):
    def test_wrong_face_leaves_clamp_open(self):
        checklist = self.new_checklist()
        failure = self.install(checklist, 0, 'wrong', actual_face='back', status=409)
        self.assertEqual(failure, {'error': 'wrong_face', 'piece_id': 'Z', 'expected_face': 'front'})
        self.assertEqual(self.get('/frames/EXACT/mounts'), {'mounts': []})
        self.assertEqual((self.count('installations'), self.count('mount_receipts')), (0, 0))
        installed = self.install(checklist, 0, 'right')
        self.assertEqual(installed['installation']['actual_face'], 'front')
        self.assertEqual(installed['current'], installed['installation'])
        self.assertEqual(self.get('/frames/EXACT/mounts')['mounts'], [installed['installation']])

    def test_wrong_clamp_and_piece_do_not_create_evidence(self):
        checklist = self.new_checklist()
        wrong = self.install(checklist, 0, 'wrong', clamp_id='rail-2', status=409)
        self.assertEqual(wrong['error'], 'wrong_clamp')
        off_list = self.post('/mounts', checklist_id=checklist['checklist_id'], piece_id='other',
                             clamp_id='rail-9', actual_face='front', request_id='off-list', status=409)
        self.assertEqual(off_list['error'], 'piece_off_checklist')
        self.assertEqual(self.get('/frames/EXACT/mounts')['mounts'], [])
        self.assertEqual(self.count('installations'), 0)

    def test_shared_clamp(self):
        first = self.new_checklist()
        second = self.issue(first['release_id'], 'issue-2')['checklist']
        installed = self.install(first, 0, 'mount-1')['installation']
        denied = self.install(second, 0, 'mount-2', status=409)
        self.assertEqual((denied['error'], denied['mount_id']), ('clamp_occupied', installed['mount_id']))
        self.assertEqual(self.count('installations'), 1)
        self.assertEqual(self.get('/frames/EXACT/mounts')['mounts'], [installed])
        narrow = self.plan('NARROW', gap_mm=9)
        other = self.issue(narrow['layout_id'], 'issue-3')['checklist']
        self.assertEqual(self.install(other, 0, 'mount-3')['installation']['frame_id'], 'NARROW')

    def test_old_removal_cannot_clear_new_mount(self):
        checklist = self.new_checklist()
        first = self.install(checklist, 0, 'mount-1')['installation']
        removed = self.remove(first['mount_id'], 'remove-1')
        self.assertEqual(removed['removal']['clamp_id'], 'rail-9')
        self.assertEqual(self.get(f"/mounts/{first['mount_id']}/removal"), removed['removal'])
        self.assertEqual(self.get('/frames/EXACT/mounts')['mounts'], [])
        second = self.install(checklist, 0, 'mount-2')['installation']
        self.assertNotEqual(first['mount_id'], second['mount_id'])
        self.assertEqual(self.remove(first['mount_id'], 'remove-new', status=409)['error'],
                         'mount_no_longer_current')
        self.assertEqual(self.get('/frames/EXACT/mounts')['mounts'], [second])
        self.assertEqual(self.count('removals'), 1)

    def test_unknown_installation_removal(self):
        checklist = self.new_checklist()
        current = self.install(checklist, 0, 'mount-1')['installation']
        self.assertEqual(self.remove('M-99', 'remove-1', status=404)['error'], 'unknown_mount')
        self.assertEqual(self.get('/frames/EXACT/mounts')['mounts'], [current])
        self.assertEqual(self.count('removals'), 0)

    def test_install_replay_distinguishes_receipt_from_current(self):
        checklist = self.new_checklist()
        first = self.install(checklist, 0, 'mount-1')
        old_id = first['installation']['mount_id']
        self.remove(old_id, 'remove-1')
        vacant = self.install(checklist, 0, 'mount-1')
        self.assertIsNone(vacant['current'])
        self.assertEqual(vacant['receipt'], first['receipt'])
        second = self.install(checklist, 0, 'mount-2')
        replay = self.install(checklist, 0, 'mount-1')
        self.assertEqual(replay['receipt'], first['receipt'])
        self.assertEqual(replay['installation'], first['installation'])
        self.assertEqual(replay['current'], second['installation'])
        self.assertEqual(self.install(checklist, 0, 'mount-1', actual_face='back', status=409)['error'],
                         'mount_request_changed')
        self.assertEqual(self.get(f'/mounts/{old_id}'), first['installation'])
        self.assertEqual(self.count('installations'), 2)

    def test_remove_replay_preserves_replacement(self):
        checklist = self.new_checklist()
        first = self.install(checklist, 0, 'mount-1')['installation']
        removal = self.remove(first['mount_id'], 'remove-1')
        replacement = self.install(checklist, 0, 'mount-2')['installation']
        self.assertEqual(self.remove(first['mount_id'], 'remove-1'), removal)
        self.assertEqual(self.remove(replacement['mount_id'], 'remove-1', status=409)['error'],
                         'remove_request_changed')
        self.remove(first['mount_id'], 'remove-2', status=409)
        self.assertEqual(self.get('/frames/EXACT/mounts')['mounts'], [replacement])
        self.assertEqual(self.count('removals'), 1)
