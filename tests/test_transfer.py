"""Offline regression tests. No credentials or requests to providers."""
import io
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import film
from pipeline import remote_storage, storage
from pipeline.common import ROOT, read, save


class TransferTest(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.dict(os.environ, {}, clear=True))
        self.work = Path(self.enterContext(tempfile.TemporaryDirectory(dir=ROOT)))
        self.project = self.work / 'clip'
        script = self.work / 'lesson.md'
        script.write_text('Проект: 1\n[00:00–00:30] Эпизод 1. А\nНачало\n'
                          '[00:30–01:00] Эпизод 2. Б\nФинал')
        film.initialize(self.project, script, 'REVIEW')

    def test_lesson(self):
        self.assertEqual(len(read(self.project / 'production.json')['chapters']), 2)
        self.assertEqual((self.project / 'ch02/brief.md').read_text().strip(), 'Финал')
        self.assertFalse((self.project / 'ch01/voice/voice.txt').read_text())

    def test_portable_text(self):
        (self.project / '.env').touch()
        (self.project / 'auth.json').touch()
        (self.project / 'logo.png').touch()
        with patch('sys.stdout', new_callable=io.StringIO) as out:
            storage.checkpoint(self.project)
        self.assertIn('ch02/voice/voice.txt', out.getvalue())
        for name in ('.env', 'auth.json', 'logo.png'):
            self.assertNotIn(name, out.getvalue())

    def test_assets(self):
        logo = self.project / 'logo.png'
        logo.write_bytes(b'test')
        with patch('pipeline.local_storage.ROOT', self.work):
            storage.sync(self.project)
            logo.unlink()
            storage.sync(self.project, True)
            self.assertEqual(logo.read_bytes(), b'test')

    def test_multimedia(self):
        track = self.work / 'rain.mp3'
        track.write_bytes(b'fixture')
        track.with_suffix('.txt').write_text('fixture')
        save(self.project / 'ch01/storyboard.json', {'tracks':['rain.mp3']})
        with patch('pipeline.common.selected_track', return_value=track):
            self.assertIn(track, list(storage.media(self.project)))
            self.assertIn(track.with_suffix('.txt'), list(storage.media(self.project)))

    def test_no_remote_without_consent(self):
        with patch.dict(os.environ, R2_TRANSPORT='actions'):
            self.assertFalse(storage.via_actions())

    def test_transfer_deduplicates(self):
        sha = '1'*64
        with patch.object(remote_storage, 'request', return_value={sha:'test'}), patch.object(
                remote_storage, 'transfer') as transfer:
            remote_storage.sync(self.project, {'a':sha, 'b':sha})
            self.assertEqual(transfer.call_count, 1)

    def test_transfer_requires_hash(self):
        sha = '0'*64
        dst = self.work / 'voice.wav'
        url = 'https://' + 'a'*32 + '.r2.cloudflarestorage.com/test/' + sha
        with patch('urllib.request.build_opener') as op:
            op.return_value.open.return_value = io.BytesIO(b'incomplete')
            with self.assertRaisesRegex(ValueError, 'SHA256'):
                remote_storage.transfer(dst, url, sha, True)
        self.assertFalse(dst.exists())

    def test_transfer_rejects_other_hosts(self):
        with self.assertRaises(ValueError):
            remote_storage.transfer(self.work / 'sample', 'https://example.invalid/', '0'*64, True)

    def test_existing_voice(self):
        folder = self.project / 'ch01/voice'
        (folder / 'voice.txt').write_text('Текст проверен')
        name = str((folder / 'voice.wav').relative_to(ROOT))
        save(self.project / 'media.json', {name: '1'*64})
        with patch.dict(os.environ, GITHUB_ACTIONS='true'), self.assertRaisesRegex(ValueError, 'restore'):
            film.voice(folder.parent, 'gemini')

    def test_change_of_approval(self):
        record = {'review':'проверка','approved':'да'}
        state = {'chapters': {'ch01':record}, 'mode':'REVIEW'}
        with patch('film.current', return_value=True):
            self.assertTrue(film.ready(self.project / 'ch01', state))
            del record['approved']
            self.assertFalse(film.ready(self.project / 'ch01', state))
