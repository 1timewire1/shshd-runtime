"""The sequel's object names in Classic's casing (owner, 2026-11-30): claire_round_style.display_name."""
import unittest

from exp_runtime.claire_round_style import display_name


class SequelNames(unittest.TestCase):
    def test_each_word_capitalised_small_words_and_acronyms_kept(self):
        for written, shown in (('Bag of apples', 'Bag of Apples'), ('Emergency evacuation plan', 'Emergency Evacuation Plan'),
                               ('ECG machine', 'ECG Machine'), ('T-shirt', 'T-Shirt'), ('I.V. stand', 'I.V. Stand'),
                               ('WiFi router', 'WiFi Router'), ('Vase with flower', 'Vase with Flower'),
                               ('a pair of shoes', 'A Pair of Shoes'), ('PIllow', 'Pillow'), ('Bag of IDs', 'Bag of IDs'),
                               ('Tennisr acket', 'Tennis Racket'), ('WI FI sticker', 'Wi-Fi Sticker')):
            with self.subTest(written=written):
                self.assertEqual(display_name(written, 'ch2rounds'), shown)

    def test_only_the_sequel_is_recased(self):
        for source in ('chcrounds', 'ust', None):
            self.assertEqual(display_name('Bag of apples', source), 'Bag of apples')


if __name__ == '__main__':
    unittest.main()
