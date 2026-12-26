from types import SimpleNamespace
from unittest import TestCase

from video.scripts.transcribe import timings


class TimingTest(TestCase):
    def test_restore_script(self):
        word = SimpleNamespace(start=0.1, end=0.35, probability=0.71234, word='слово')
        result = timings(iter([SimpleNamespace(words=[word])]), 'Слово.')
        self.assertEqual(result, [dict(text='Слово.', startMs=100, endMs=350,
                                       timestampMs=225, confidence=.712)])

    def test_empty_recording(self):
        with self.assertRaises(ValueError):
            timings([SimpleNamespace(words=[])])
