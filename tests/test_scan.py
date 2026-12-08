from tests.fixtures import ExhibitCase


class SeamScanTests(ExhibitCase):
    """Scan policy: unclipping an original mount mid-scan interrupts the sample for good."""

    def open_scan(self, checklist, request_id='open-scan', *, status=200):
        return self.post('/seam-scans', checklist_id=checklist['checklist_id'],
                         request_id=request_id, status=status)

    def scan_path(self, opened):
        return '/seam-scans/' + opened['scan_id']

    def end_scan(self, opened, request_id='end-scan', sample_id='sample-1', *, status=200):
        return self.post(self.scan_path(opened) + '/end', request_id=request_id,
                         sample_id=sample_id, status=status)

    def scan_handover(self, checklist, scan_id, operation_id='sign-scan', *, status=200):
        return self.post('/handovers', checklist_id=checklist['checklist_id'],
                         operation_id=operation_id, scan_id=scan_id, status=status)

    def two_piece_checklist(self):
        checklist = self.new_checklist()
        mounts = [self.install(checklist, i, f'clip-{i}')['installation']['mount_id']
                  for i in range(2)]
        return checklist, mounts

    def test_open_requires_two_mounted_pieces_of_the_sheet(self):
        checklist = self.new_checklist()
        first = self.install(checklist, 0, 'clip-0')['installation']
        failure = self.open_scan(checklist, status=409)
        self.assertEqual(failure['error'], 'scan_pieces_not_mounted')
        self.assertEqual(failure['missing_pieces'], ['A'])
        self.assertEqual(self.get('/frames/EXACT/mounts')['mounts'], [first])
        self.assertEqual(self.count('seam_scans'), 0)
        second = self.install(checklist, 1, 'clip-1')['installation']
        opened = self.open_scan(checklist)
        self.assertEqual(opened, {'scan_id': opened['scan_id'],
                                  'checklist_id': checklist['checklist_id'],
                                  'mount_ids': [first['mount_id'], second['mount_id']]})

    def test_three_piece_sheet_cannot_open_two_piece_scan(self):
        self.post('/materials', kind='piece', piece_id='C', color='blue', height_mm=8,
                  width_edge='hem', edges=[{'name': 'hem', 'length_mm': 8}])
        release = self.plan(piece_ids=('Z', 'A', 'C'), gap_mm=0)
        checklist = self.issue(release['layout_id'], 'side-sheet')['checklist']
        for index, name in enumerate(('c-z', 'c-a', 'c-c')):
            self.install(checklist, index, name)
        failure = self.open_scan(checklist, status=409)
        self.assertEqual(failure['error'], 'scan_requires_two_pieces')
        self.assertEqual(self.count('seam_scans'), 0)

    def test_one_scan_per_frame(self):
        checklist, _ = self.two_piece_checklist()
        opened = self.open_scan(checklist)
        failure = self.open_scan(checklist, 'second-scan', status=409)
        self.assertEqual(failure['error'], 'scan_in_progress')
        self.assertEqual(failure['scan_id'], opened['scan_id'])
        self.end_scan(opened)
        other = self.issue(checklist['release_id'], 'issue-2')['checklist']
        for index, name in enumerate(('other-z', 'other-a')):
            self.install(other, index, name, status=409)
        reopened = self.open_scan(checklist, 'third-scan')
        self.assertNotEqual(reopened['scan_id'], opened['scan_id'])

    def test_unfinished_scan_returns_202_without_closeout(self):
        checklist, _ = self.two_piece_checklist()
        opened = self.open_scan(checklist)
        self.assertEqual(self.get(self.scan_path(opened))['status'], 'scanning')
        failure = self.scan_handover(checklist, opened['scan_id'], status=202)
        self.assertEqual(failure['error'], 'scan_not_finished')
        self.assertEqual(self.get('/checklists/' + checklist['checklist_id'] + '/closeouts')['closeouts'], [])
        self.assertEqual((self.count('handover_manifests'), self.count('handover_index')), (0, 0))

    def test_valid_scan_signs_with_original_mounts_after_unclip(self):
        checklist, mounts = self.two_piece_checklist()
        opened = self.open_scan(checklist)
        finished = self.end_scan(opened, sample_id='sample-before-unclip')
        self.assertEqual(finished['status'], 'valid')
        self.assertEqual(finished['sample_id'], 'sample-before-unclip')
        self.assertEqual(self.get(self.scan_path(opened)),
                         {'scan_id': opened['scan_id'], 'checklist_id': checklist['checklist_id'],
                          'mount_ids': mounts, 'status': 'valid', 'sample_id': 'sample-before-unclip'})
        self.remove(mounts[0], 'unclip-z')
        replacement = self.install(checklist, 0, 'reclip-z')['installation']['mount_id']
        self.assertEqual(self.get(self.scan_path(opened))['status'], 'valid')
        signed = self.scan_handover(checklist, opened['scan_id'], 'sign-late')
        self.assertEqual(signed['scan_id'], opened['scan_id'])
        self.assertEqual(signed['sample_id'], 'sample-before-unclip')
        self.assertEqual([line['mount_id'] for line in signed['lines']], mounts)
        self.assertEqual(self.get('/handovers/' + signed['handover_id']), signed)
        current = {item['piece_id']: item['mount_id'] for item in self.get('/frames/EXACT/mounts')['mounts']}
        self.assertEqual(current['Z'], replacement)
        self.assertEqual(self.get('/checklists/' + checklist['checklist_id'] + '/closeouts')['closeouts'],
                         [{'checklist_id': checklist['checklist_id'], 'handover_id': signed['handover_id']}])

    def test_first_unclip_during_scan_interrupts_permanently(self):
        checklist, mounts = self.two_piece_checklist()
        opened = self.open_scan(checklist)
        path = self.scan_path(opened)
        self.assertEqual(self.get(path)['status'], 'scanning')
        self.remove(mounts[0], 'unclip-z')
        self.assertEqual(self.get(path)['status'], 'interrupted')
        self.install(checklist, 0, 'reclip-z')
        self.assertEqual(self.get(path)['status'], 'interrupted')
        finished = self.end_scan(opened, sample_id='interrupted-sample')
        self.assertEqual(finished['status'], 'interrupted')
        self.assertEqual(finished['sample_id'], 'interrupted-sample')
        self.assertEqual(self.scan_handover(checklist, opened['scan_id'], status=409)['error'],
                         'scan_interrupted')
        self.assertEqual(self.get('/checklists/' + checklist['checklist_id'] + '/closeouts')['closeouts'], [])
        self.assertEqual((self.count('handover_manifests'), self.count('handover_index')), (0, 0))
        self.assertEqual(self.get(path),
                         {'scan_id': opened['scan_id'], 'checklist_id': checklist['checklist_id'],
                          'mount_ids': mounts, 'status': 'interrupted',
                          'sample_id': 'interrupted-sample'})

    def test_interrupted_scan_must_end_before_new_scan(self):
        checklist, mounts = self.two_piece_checklist()
        opened = self.open_scan(checklist)
        self.remove(mounts[0], 'unclip-z')
        self.install(checklist, 0, 'reclip-z')
        failure = self.open_scan(checklist, 'second-scan', status=409)
        self.assertEqual(failure['error'], 'scan_in_progress')
        self.end_scan(opened)
        self.assertEqual(self.get(self.scan_path(opened))['status'], 'interrupted')
        reopened = self.open_scan(checklist, 'second-scan')
        self.assertNotEqual(reopened['scan_id'], opened['scan_id'])

    def test_other_clamp_removal_does_not_interrupt(self):
        self.post('/materials', kind='piece', piece_id='C', color='blue', height_mm=8,
                  width_edge='hem', edges=[{'name': 'hem', 'length_mm': 8}])
        release = self.plan(piece_ids=('Z', 'A', 'C'), gap_mm=0)
        side = self.issue(release['layout_id'], 'side-sheet')['checklist']
        outside = self.install(side, 2, 'clip-c')['installation']
        checklist, mounts = self.two_piece_checklist()
        opened = self.open_scan(checklist)
        self.remove(outside['mount_id'], 'unclip-c')
        self.assertEqual(self.get(self.scan_path(opened))['status'], 'scanning')
        finished = self.end_scan(opened)
        self.assertEqual(finished['status'], 'valid')

    def test_scan_of_other_sheet_is_rejected(self):
        checklist, _ = self.two_piece_checklist()
        opened = self.open_scan(checklist)
        self.end_scan(opened)
        other = self.issue(checklist['release_id'], 'issue-2')['checklist']
        failure = self.scan_handover(other, opened['scan_id'], status=409)
        self.assertEqual(failure['error'], 'scan_checklist_mismatch')
        self.assertEqual(self.count('handover_manifests'), 0)
        self.assertEqual(self.get('/checklists/' + other['checklist_id'] + '/closeouts')['closeouts'], [])

    def test_scan_replays_and_unknown_references(self):
        checklist, mounts = self.two_piece_checklist()
        request = {'checklist_id': checklist['checklist_id'], 'request_id': 'open-scan'}
        opened = self.open_scan(checklist)
        self.assertEqual(self.post('/seam-scans', **request), opened)
        other = self.issue(checklist['release_id'], 'issue-2')['checklist']
        self.assertEqual(self.post('/seam-scans', status=409, request_id='open-scan',
                                   checklist_id=other['checklist_id'])['error'], 'scan_request_changed')
        self.assertEqual(self.post('/seam-scans', status=404, request_id='fresh',
                                   checklist_id='C-99')['error'], 'unknown_checklist')
        end = {'request_id': 'end-scan', 'sample_id': 'sample-1'}
        finished = self.end_scan(opened)
        self.assertEqual(self.post(self.scan_path(opened) + '/end', **end), finished)
        self.assertEqual(self.post(self.scan_path(opened) + '/end', status=409,
                                   request_id='end-scan', sample_id='changed')['error'],
                         'scan_end_request_changed')
        self.assertEqual(self.post(self.scan_path(opened) + '/end', status=409,
                                   request_id='end-again', sample_id='sample-1')['error'],
                         'scan_already_ended')
        self.assertEqual(self.post('/seam-scans/S-99/end', status=404, request_id='end-unknown',
                                   sample_id='sample-1')['error'], 'unknown_scan')
        signed = self.scan_handover(checklist, opened['scan_id'])
        self.assertEqual(self.scan_handover(checklist, opened['scan_id']), signed)
        plain = self.post('/handovers', checklist_id=checklist['checklist_id'],
                          operation_id='sign-scan', status=409)
        self.assertEqual(plain['error'], 'handover_request_changed')
        self.assertEqual(self.post('/handovers', checklist_id=checklist['checklist_id'],
                                   operation_id='fresh-sign', scan_id='S-99', status=404)['error'],
                         'unknown_scan')
        self.assertEqual(self.count('checklist_closeouts'), 1)

    def test_plain_handover_without_scan_unchanged(self):
        checklist, _ = self.two_piece_checklist()
        manifest = self.handover(checklist, 'plain-sign')
        self.assertNotIn('scan_id', manifest)
        self.assertNotIn('sample_id', manifest)
        self.assertEqual(self.get('/handovers/' + manifest['handover_id']), manifest)
