import contextlib, io, os, stat, tempfile, unittest
from unittest import mock

import paper_otp as p

HERE = os.path.dirname(os.path.abspath(__file__))
DEMO = 'a' * 16

class CodeTests(unittest.TestCase):
    def test_rfc4226_vectors(self):
        secret = 'GEZDGNBVGY3TQOJQGEZDGNBVGY3TQOJQ'     # '12345678901234567890'
        self.assertEqual([p.get_hotp(secret, i) for i in range(10)],
            ['755224', '287082', '359152', '969429', '338314',
             '254676', '287922', '162583', '399871', '520489'])

    def test_matches_original_example(self):
        with open(os.path.join(HERE, 'example.txt')) as f:
            self.assertEqual(p.text_version(DEMO), f.read().rstrip('\n').split('\n'))

    def test_coordinates(self):
        self.assertEqual((p.num_to_xy(0), p.num_to_xy(99)), ('A1', 'K0'))
        for i in range(p.NUM_CODES):
            self.assertEqual(p.xy_to_num(p.num_to_xy(i)), i)
        for bad in ['', 'A', 'I1', 'AA', '1A', 'A10', 'A\u00b2']:
            with self.assertRaises(ValueError):
                p.xy_to_num(bad)

    def test_guesses(self):
        for good in ['003773', '3773', 3773, '003 773']:
            self.assertTrue(p.valid_guess_xy(DEMO, 'k1', good))
        for bad in ['003774', '', 'abc', '-3773', '0003773', '\u0663']:
            self.assertFalse(p.valid_guess_xy(DEMO, 'K1', bad))

    def test_secrets(self):
        self.assertEqual(len(p.decode_secret(p.new_secret())), 20)
        self.assertNotEqual(p.new_secret(), p.new_secret())
        self.assertEqual(p.decode_secret('mfrg g===\n'), b'abc')
        for bad in ['', '====', '0189', 'a']:
            with self.assertRaises(ValueError):
                p.decode_secret(bad)

    def test_halves_combine(self):
        values = p.calc_values(DEMO)
        for value, a, b in zip(values, *p.modulate(values)):
            self.assertEqual((a.count(' '), b.count(' ')), (3, 3))
            self.assertEqual(''.join(y if x == ' ' else x for x, y in zip(a, b)), value)

class CommandTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.pdf = os.path.join(tmp.name, 'card.pdf')
        self.secret = os.path.join(tmp.name, 'card.secret')

    def run_cmd(self, *args):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            status = p.main(args)
        return status, out.getvalue(), err.getvalue()

    def test_new_then_check(self):
        self.assertEqual(self.run_cmd('new', self.pdf)[0], 0)
        with open(self.pdf, 'rb') as f:
            self.assertTrue(f.read().startswith(b'%PDF-'))
        with open(self.secret) as f:
            code = p.get_hotp(f.read(), p.xy_to_num('B7'))
        if os.name == 'posix':
            for path in (self.pdf, self.secret):
                self.assertEqual(stat.S_IMODE(os.stat(path).st_mode), 0o600)
        self.assertEqual(self.run_cmd('check', self.secret, 'B7', code)[:2], (0, 'valid\n'))
        with mock.patch('builtins.input', return_value=code):
            self.assertEqual(self.run_cmd('check', self.secret, 'b7')[0], 0)
        self.assertEqual(self.run_cmd('check', self.secret, 'B7', 'nope')[:2], (1, 'INVALID\n'))
        self.assertEqual(self.run_cmd('check', self.secret, 'Z7', code)[0], 2)

    def test_never_overwrites(self):
        with open(self.pdf, 'w') as f:
            f.write('mine')
        self.assertEqual(self.run_cmd('new', self.pdf)[0], 2)
        self.assertFalse(os.path.exists(self.secret))
        with open(self.pdf) as f:
            self.assertEqual(f.read(), 'mine')
        os.unlink(self.pdf)
        with open(self.secret, 'w') as f:
            f.write('mine')
        self.assertEqual(self.run_cmd('new', self.pdf)[0], 2)
        self.assertFalse(os.path.exists(self.pdf))
        with open(self.secret) as f:
            self.assertEqual(f.read(), 'mine')

    def test_existing_secret(self):
        with mock.patch('sys.stdin', io.StringIO(DEMO + '\n')):
            status, _, err = self.run_cmd('pdf', '-', self.pdf, '--paper', 'letter')
        self.assertEqual(status, 0)
        self.assertIn('only 80 bits', err)
        self.assertTrue(os.path.exists(self.pdf))

if __name__ == '__main__':
    unittest.main()
