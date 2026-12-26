import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import film
from pipeline import common, narration, quality, storage
from pipeline.common import ROOT, read, save
from video.scripts import tts, tts_lumean


class CourseTest(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.dict(os.environ, {}, clear=False))
        for key in ('ALLOW_TTS', 'ALLOW_ALIGN', 'ALLOW_R2'):
            os.environ.pop(key, None)
        self.folder = Path(self.enterContext(tempfile.TemporaryDirectory(dir=ROOT)))
        self.project = self.folder / 'city'
        script = self.folder / 'scenario.md'
        script.write_text('## Глава 1\nТекст диктора')
        film.initialize(self.project, script, 'MANUAL')
        self.ch = self.project / 'ch01'
        self.voice = self.ch / 'voice'
        (self.voice / 'voice.txt').write_text('Текст диктора')

    def test_network_is_opt_in(self):
        with patch('subprocess.run', side_effect=AssertionError), patch('urllib.request.urlopen', side_effect=AssertionError):
            for service in ['gemini', 'lumean']:
                with self.assertRaisesRegex(ValueError, 'ALLOW_TTS'):
                    film.voice(self.ch, service)
            with self.assertRaises(SystemExit):
                tts._keys()
            self.assertFalse(storage.use_r2())

    def test_mocked_voice(self):
        with patch.dict(os.environ, ALLOW_TTS='1', GEMINI_API_KEY='dummy'), patch.object(
            tts, '_post', return_value={'candidates':[{'content':{'parts':[{'inlineData':{'data':'AAAA'}}]}}]}
        ):
            self.assertEqual(tts.synth('Тест', 'Orus', 'test', ''), bytes(3))
        with patch.object(tts_lumean, 'find_order', return_value={'id':'a'*36}), patch.object(
            tts_lumean, 'api', side_effect=AssertionError
        ):
            self.assertEqual(tts_lumean.order('id', 'test', 'text'), 'a'*36)

    def test_local_copy(self):
        wav = self.voice / 'voice.wav'
        wav.write_bytes(b'local')
        with patch('pipeline.local_storage.ROOT', self.folder):
            storage.sync(self.project)
            wav.unlink()
            storage.sync(self.project, True)
            self.assertEqual(wav.read_bytes(), b'local')
            wav.write_bytes(b'edit')
            with self.assertRaisesRegex(ValueError, 'отличается'):
                storage.sync(self.project, True)

    def test_bad_manifest(self):
        save(self.project / 'media.json', {'../outside.wav':'0'*64})
        with self.assertRaises(ValueError):
            storage.sync(self.project, True)

    def test_scene_spec(self):
        anim = self.ch / 'anim'
        shutil.copytree(ROOT / 'examples/anim', anim, dirs_exist_ok=True)
        build = [sys.executable, ROOT / 'tools/build_scenes_json.py', anim]
        subprocess.run(build, check=True, capture_output=True)
        self.assertEqual(read(anim / 'scenes.json')['scenes'][0]['id'], 'scene-01_scale')
        svg = next(anim.rglob('*.svg'))
        svg.write_text(svg.read_text().replace('dot', 'gone'))
        self.assertNotEqual(subprocess.run(build, capture_output=True).returncode, 0)

    def test_incomplete_stock(self):
        save(self.ch / 'storyboard.json', read(ROOT / 'examples/storyboard.json'))
        save(self.voice / 'source.json', {'text':common.digest(self.voice / 'voice.txt')})
        save(self.voice / 'voice.captions.json', read(ROOT / 'examples/voice.captions.json'))
        (self.ch / 'stock/clip.mp4').touch()
        with patch.object(quality, 'duration', return_value=4), self.assertRaisesRegex(ValueError, 'LICENSES'):
            quality.check_edit(self.ch)

    def test_offline_record(self):
        audio = self.folder / 'record.wav'
        subprocess.run(['ffmpeg','-v','error','-f','lavfi','-i','anullsrc','-t','4',audio], check=True)
        narration.attach(self.ch, audio, ROOT / 'examples/voice.captions.json')
        self.assertEqual(read(self.voice / 'source.json')['text'], common.digest(self.voice / 'voice.txt'))
        with self.assertRaises(ValueError):
            narration.attach(self.ch, audio, None)
        with self.assertRaisesRegex(ValueError, 'ALLOW_ALIGN'):
            film.align(self.ch)

    def test_invalid_slug(self):
        result = subprocess.run([sys.executable, ROOT / 'film.py', 'status', '../bad'], capture_output=True)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('латиницу', result.stderr.decode())

    def test_credits_and_script(self):
        self.assertEqual(len(read(ROOT / 'examples/storyboard.json')['shots']), 3)
        with self.assertRaises(ValueError):
            common.selected_track('../private.mp3')
