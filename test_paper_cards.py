import os, stat, tempfile, unittest
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

import paper_cards as pc
import paper_otp

class CardTests:
    "run against each kind of storage, below"

    def setUp(self):
        self.storage = self.make_storage()
        self.card = pc.Card.new(self.storage)

    def code(self, card, position):
        return paper_otp.get_hotp(self.storage.load(card.id).secret, paper_otp.xy_to_num(position))

    def wrong(self, card, position):
        return '%06d' % ((int(self.code(card, position)) + 1) % 1000000)

    def test_code_works_once(self):
        code = self.code(self.card, self.card.challenge())
        self.assertTrue(self.card.verify(code))
        self.assertFalse(self.card.verify(code))
        self.assertEqual(self.card.remaining, 99)
        self.assertFalse(self.card.locked)

    def test_needs_a_challenge(self):
        self.assertFalse(self.card.verify(self.code(self.card, 'A1')))
        self.assertEqual(self.card.remaining, 100)

    def test_challenge_stays_until_answered(self):
        position = self.card.challenge()
        self.assertFalse(self.card.verify(self.wrong(self.card, position)))
        again = pc.Card.load(self.storage, self.card.id)
        self.assertEqual({again.challenge() for _ in range(20)}, {position})
        self.assertTrue(again.verify(self.code(again, position)))

    def test_whole_card(self):
        seen = []
        for left in range(100, 0, -1):
            self.assertEqual(self.card.remaining, left)
            self.assertEqual(self.card.running_low, left <= 10)
            seen.append(self.card.challenge())
            self.assertTrue(self.card.verify(self.code(self.card, seen[-1])))
        self.assertEqual(len(set(seen)), 100)
        self.assertNotEqual(seen, [paper_otp.num_to_xy(i) for i in range(100)])
        with self.assertRaises(pc.CardUsedUp):
            self.card.challenge()

    def test_locks(self):
        position = self.card.challenge()
        for guess in [self.wrong(self.card, position), '', 'junk', None, 'x' * 1000]:
            self.assertFalse(self.card.locked)
            self.assertFalse(self.card.verify(guess))
        self.assertTrue(self.card.locked)
        with self.assertRaises(pc.CardLocked):
            self.card.verify(self.code(self.card, position))
        with self.assertRaises(pc.CardLocked):
            self.card.challenge()
        self.card.unlock()
        self.assertEqual(self.card.challenge(), position)
        self.assertTrue(self.card.verify(self.code(self.card, position)))

    def test_right_code_resets_failures(self):
        for _ in range(3):
            position = self.card.challenge()
            for _ in range(pc.MAX_FAILURES - 1):
                self.card.verify(self.wrong(self.card, position))
            self.assertTrue(self.card.verify(self.code(self.card, position)))

    def together(self, func, count=8):
        "call func from many threads at the same moment"
        barrier = Barrier(count)
        def run(_):
            barrier.wait()
            try:
                return func()
            except pc.CardError as e:
                return type(e)
        with ThreadPoolExecutor(count) as pool:
            return list(pool.map(run, range(count)))

    def test_simultaneous_logins(self):
        for _ in range(10):
            positions = self.together(self.card.challenge)
            self.assertEqual(len(set(positions)), 1)
            code = self.code(self.card, positions[0])
            self.assertEqual(self.together(lambda: self.card.verify(code)).count(True), 1)
        self.assertEqual(self.card.remaining, 90)

    def test_simultaneous_guesses_are_all_counted(self):
        wrong = self.wrong(self.card, self.card.challenge())
        results = self.together(lambda: self.card.verify(wrong))
        self.assertEqual(results.count(False), pc.MAX_FAILURES)
        self.assertEqual(results.count(pc.CardLocked), 8 - pc.MAX_FAILURES)

    def test_cards_are_separate(self):
        other = pc.Card.new(self.storage)
        self.card.challenge()
        self.assertTrue(self.card.verify(self.code(self.card, self.card.challenge())))
        self.assertEqual(other.remaining, 100)
        self.card.delete()
        for use in [self.card.challenge, lambda: self.card.verify('1'),
                    lambda: pc.Card.load(self.storage, self.card.id)]:
            with self.assertRaises(pc.UnknownCard):
                use()
        other.challenge()

    def test_pdf_and_repr(self):
        self.assertTrue(self.card.pdf('letter').startswith(b'%PDF-'))
        state = self.storage.load(self.card.id)
        self.assertNotIn(state.secret, repr(state) + repr(self.card))

class MemoryTests(CardTests, unittest.TestCase):
    def make_storage(self):
        return pc.MemoryStorage()

class SQLiteTests(CardTests, unittest.TestCase):
    def make_storage(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = os.path.join(tmp.name, 'cards.db')
        return pc.SQLiteStorage(self.path)

    def test_survives_restart(self):
        position = self.card.challenge()
        card = pc.Card.load(pc.SQLiteStorage(self.path), self.card.id)
        self.assertEqual(card.challenge(), position)

    @unittest.skipUnless(os.name == 'posix', "needs POSIX permissions")
    def test_file_is_private(self):
        self.assertEqual(stat.S_IMODE(os.stat(self.path).st_mode), 0o600)

if __name__ == '__main__':
    unittest.main()
