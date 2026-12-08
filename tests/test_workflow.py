import json
import unittest

from tests.fixtures import ExhibitCase


class WorkflowTests(ExhibitCase):
    def test_exhibit_day_over_http(self):
        inputs = {
            'frame_id': 'EXACT', 'inner_width_mm': 190, 'piece_ids': ['Z', 'A'],
            'named_edge': 'hem', 'widths_mm': [80, 100], 'gap_mm': 10,
            'target_faces': ['front', 'back'], 'clamp_order': ['rail-9', 'rail-2', 'rail-5'],
        }
        measured_widths = []
        for piece_id in inputs['piece_ids']:
            piece = self.get(f'/materials/piece/{piece_id}')
            self.assertEqual(piece['width_edge'], inputs['named_edge'])
            measured_widths.append(next(edge['length_mm'] for edge in piece['edges']
                                        if edge['name'] == inputs['named_edge']))
        self.assertEqual(measured_widths, inputs['widths_mm'])
        frame = self.get('/materials/frame/EXACT')
        self.assertEqual(frame['clamps'], inputs['clamp_order'])
        self.assertEqual(frame['inner_width_mm'], inputs['inner_width_mm'])

        draft = self.plan(faces=tuple(inputs['target_faces']), freeze=False)
        self.assertEqual(draft['total_width_mm'], 190)
        self.issue(draft['layout_id'], 'school', status=409)
        frozen = self.plan(faces=tuple(inputs['target_faces']))
        expected = {'intervals': [['Z', 0, 80], ['A', 90, 190]], 'total_width_mm': 190}
        actual = {'intervals': [[line['piece_id'], line['start_mm'], line['end_mm']] for line in frozen['lines']],
                  'total_width_mm': frozen['total_width_mm']}
        self.assertEqual(actual, expected)
        checklist = self.issue(frozen['layout_id'], 'school', '展厅布置员')['checklist']
        self.assertEqual(checklist['release_id'], frozen['layout_id'])
        self.assertEqual([line['clamp_id'] for line in checklist['lines']], ['rail-9', 'rail-2'])
        first = self.install(checklist, 0, 'clip-z')['installation']
        self.assertEqual(self.handover(checklist, 'attempt', status=409)['missing_pieces'], ['A'])
        second = self.install(checklist, 1, 'clip-a')['installation']
        signed = self.handover(checklist, 'signed')
        self.assertEqual(signed['release_id'], frozen['layout_id'])
        self.assertEqual(signed['checklist_id'], checklist['checklist_id'])
        self.remove(first['mount_id'], 'unclip-z')
        replacement = self.install(checklist, 0, 'clip-z-again')['installation']
        self.restart()
        original = self.get(f"/handovers/{signed['handover_id']}")
        self.assertEqual(original, signed)
        self.assertEqual(self.handover(checklist, 'signed'), signed)
        current = {line['piece_id']: line for line in self.get('/frames/EXACT/mounts')['mounts']}
        downstream_expected = {
            'signed_rows': [['Z', 'rail-9', 'front', 0, 80], ['A', 'rail-2', 'back', 90, 190]],
            'signed_sources': [first['mount_id'], second['mount_id']],
            'current_z_source': replacement['mount_id'],
        }
        downstream_actual = {
            'signed_rows': [[line['piece_id'], line['clamp_id'], line['actual_face'], line['start_mm'], line['end_mm']]
                            for line in original['lines']],
            'signed_sources': [line['mount_id'] for line in original['lines']],
            'current_z_source': current['Z']['mount_id'],
        }
        self.assertEqual(downstream_actual, downstream_expected)
        self.assertNotEqual(current['Z']['mount_id'], original['lines'][0]['mount_id'])
        self.assertEqual(self.get(f"/checklists/{checklist['checklist_id']}/closeouts")['closeouts'],
                         [{'checklist_id': checklist['checklist_id'], 'handover_id': signed['handover_id']}])
        print('POINTWISE_SCENARIO ' + json.dumps({
            'case_id': 'v1', 'input': inputs, 'expected': expected, 'actual': actual,
            'downstream_expected': downstream_expected, 'downstream_actual': downstream_actual,
            'code_paths': ['app/layout/dimensions.py', 'app/layout/placement.py', 'app/layout/releases.py',
                           'app/dispatch/checklists.py', 'app/mount/install.py', 'app/mount/removal.py',
                           'app/display/signoff.py', 'app/display/history.py'],
            'oracle': '从 0 起手算 80、80+10、90+100，按登记顺序取前两夹。用各次实装响应记录原号和重装号，分别比对归档与当前查询。',
        }, ensure_ascii=False, sort_keys=True), flush=True)


if __name__ == '__main__':
    unittest.main()
