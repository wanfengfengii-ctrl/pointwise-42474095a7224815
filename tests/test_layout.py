from tests.fixtures import ExhibitCase


def placements(layout):
    return [(row['piece_id'], row['start_mm'], row['end_mm']) for row in layout['lines']]


class LayoutTests(ExhibitCase):
    def test_exact_fit(self):
        frozen = self.plan()
        self.assertEqual(frozen['status'], 'frozen')
        self.assertEqual(frozen['total_width_mm'], 190)
        self.assertEqual(placements(frozen), [('Z', 0, 80), ('A', 90, 190)])
        self.assertEqual(self.get(f"/layouts/{frozen['layout_id']}"), frozen)

    def test_input_order_named_width_and_single_piece(self):
        row = self.plan(faces=('back', 'front'))
        self.assertEqual(placements(row), [('Z', 0, 80), ('A', 90, 190)])
        self.assertEqual([line['piece']['color'] for line in row['lines']], ['indigo', 'indigo'])
        self.assertEqual([line['target_face'] for line in row['lines']], ['back', 'front'])
        reverse = self.plan(piece_ids=('A', 'Z'))
        self.assertEqual(placements(reverse), [('A', 0, 100), ('Z', 110, 190)])
        single = self.plan(piece_ids=('Z',), gap_mm=50)
        self.assertEqual((single['total_width_mm'], placements(single)), (80, [('Z', 0, 80)]))
        adjacent = self.plan(gap_mm=0)
        self.assertEqual(placements(adjacent), [('Z', 0, 80), ('A', 80, 180)])

    def test_frozen_snapshot_survives_material_maintenance(self):
        frozen = self.plan(faces=('front', 'back'))
        before = frozen['lines'][0]['piece']
        edges = [{**edge, 'length_mm': 75} if edge['name'] == 'hem' else edge for edge in before['edges']]
        self.maintain_material('piece', 'Z', edges=edges)
        self.maintain_material('frame', 'EXACT', inner_width_mm=185, clamps=['rail-2', 'rail-9'])
        draft = self.plan(freeze=False)
        self.assertEqual(placements(draft), [('Z', 0, 75), ('A', 85, 185)])
        self.assertEqual(draft['frame']['clamps'], ['rail-2', 'rail-9'])
        self.assertEqual(self.get(f"/layouts/{frozen['layout_id']}"), frozen)
        issued = self.issue(frozen['layout_id'])['checklist']
        self.assertEqual([line['clamp_id'] for line in issued['lines']], ['rail-9', 'rail-2'])
        self.assertEqual([line['target_face'] for line in issued['lines']], ['front', 'back'])

    def test_reject_overwide_release(self):
        conflict = self.plan('NARROW', status=409)
        self.assertEqual(conflict, {'error': 'layout_too_wide', 'total_width_mm': 190, 'inner_width_mm': 189})
        self.assertEqual(self.count('layout_releases'), 0)
        self.plan('NARROW', freeze=False, status=409)
        self.assertEqual(self.count('layout_drafts'), 0)
        draft = self.plan('NARROW', gap_mm=9, freeze=False)
        self.assertEqual((draft['status'], draft['total_width_mm']), ('draft', 189))
        self.assertEqual(placements(draft), [('Z', 0, 80), ('A', 89, 189)])
        self.assertEqual(self.count('layout_releases'), 0)

    def test_frame_conflicts(self):
        self.post('/materials', kind='frame', frame_id='ONE', inner_width_mm=190,
                  faces=['front'], clamps=['slot'])
        self.assertEqual(self.plan('ONE', faces=('back', 'front'), status=409)['error'], 'frame_face_conflict')
        capacity = self.plan('ONE', status=409)
        self.assertEqual(capacity, {'error': 'insufficient_clamps', 'required': 2, 'available': 1})
        self.assertEqual(self.count('layout_releases'), 0)
        draft = self.plan('ONE', freeze=False)
        self.assertEqual(draft['status'], 'draft')
        self.assertEqual(placements(draft), [('Z', 0, 80), ('A', 90, 190)])

    def test_invalid_and_unknown_layout_inputs(self):
        for gap in (None, True, -1, 1.5):
            with self.subTest(gap=gap):
                self.assertEqual(self.plan(gap_mm=gap, status=400)['error'], 'invalid_gap_mm')
        self.assertEqual(self.plan(piece_ids=(), status=400)['error'], 'invalid_layout_pieces')
        self.assertEqual(self.plan(piece_ids=('Z', 'Z'), status=400)['error'], 'duplicate_layout_piece')
        self.assertEqual(self.plan(piece_ids=('unknown',), status=404)['error'], 'unknown_piece')
        self.assertEqual(self.plan('unknown', status=404)['error'], 'unknown_frame')
        self.assertEqual(self.count('layout_releases'), 0)
