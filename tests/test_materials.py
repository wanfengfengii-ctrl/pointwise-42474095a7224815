from contextlib import closing

from app.contracts import Problem
from app.display.service import initialize_database, open_database
from app.materials.registration import load_sample_inventory
from tests.fixtures import ExhibitCase


class MaterialsTests(ExhibitCase):
    def test_sample_reload_keeps_local_edits(self):
        before = self.get('/materials/frame/EXACT')
        self.maintain_material('frame', 'EXACT', inner_width_mm=189)
        before['inner_width_mm'] = 189
        for _ in range(2):
            initialize_database(self.database, samples=True)
        self.assertEqual(self.get('/materials/frame/EXACT'), before)
        self.assertEqual(self.get('/materials/frame/NARROW')['inner_width_mm'], 189)
        for piece_id in ('Z', 'A'):
            self.assertEqual(self.get(f'/materials/piece/{piece_id}')['piece_id'], piece_id)
        self.assertEqual((self.count('pieces'), self.count('frames')), (2, 2))
        conflict = self.plan(status=409)
        self.assertEqual((conflict['total_width_mm'], conflict['inner_width_mm']), (190, 189))

    def test_registration_errors(self):
        original = self.get('/materials/piece/Z')
        for height in (None, 0, -1, 80.0, True):
            with self.subTest(height=height):
                bad = {**original, 'piece_id': 'P', 'height_mm': height}
                self.assertEqual(self.post('/materials', status=400, **bad)['error'], 'invalid_positive_mm')
        duplicate = {**original, 'piece_id': 'P', 'edges': [original['edges'][0]] * 2}
        self.assertEqual(self.post('/materials', status=400, **duplicate)['error'], 'duplicate_edge')
        missing = {**original, 'piece_id': 'P', 'width_edge': 'missing'}
        self.assertEqual(self.post('/materials', status=400, **missing)['error'], 'unknown_width_edge')
        registered = self.post('/materials', **{**original, 'piece_id': 'P'})
        self.assertEqual(registered, self.get('/materials/piece/P'))
        self.assertEqual(self.post('/materials', status=409, **{**original, 'height_mm': 44})['error'],
                         'material_exists')
        self.assertEqual(self.get('/materials/piece/Z'), original)
        self.assertEqual(self.count('pieces'), 3)

    def test_frame_validation_and_repeat_registration(self):
        original = self.get('/materials/frame/EXACT')
        for changes in ({'inner_width_mm': None}, {'faces': ['front', 'front']},
                        {'faces': ['inside']}, {'clamps': ['f', ' f ']}):
            with self.subTest(changes=changes):
                self.post('/materials', status=400, **{**original, 'frame_id': 'F', **changes})
        self.post('/materials', status=409, **{**original, 'inner_width_mm': 999})
        self.assertEqual(self.get('/materials/frame/EXACT'), original)
        self.assertEqual(self.count('frames'), 2)

    def test_invalid_sample_batch_has_no_partial_materials(self):
        valid = {**self.get('/materials/piece/Z'), 'piece_id': 'P'}
        invalid = {**self.get('/materials/frame/EXACT'), 'frame_id': 'F', 'inner_width_mm': 0}
        with self.assertRaises(Problem) as caught:
            with closing(open_database(self.database)) as db, db:
                db.execute('BEGIN IMMEDIATE')
                load_sample_inventory(db, [valid, invalid])
        self.assertEqual(caught.exception.status, 400)
        self.get('/materials/piece/P', status=404)
        self.assertEqual((self.count('pieces'), self.count('frames')), (2, 2))
