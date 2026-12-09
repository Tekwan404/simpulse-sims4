import hashlib
import io
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from zipfile import ZipFile

from tools.verify_release import REQUIRED, ROOT, verify


class ReleaseVerificationTests(unittest.TestCase):
    def make_archive(self, folder, extra=None, corrupt_source=False):
        archive = folder / 'SimPulse-fixture-win64.zip'
        sums = folder / 'SHA256SUMS.txt'
        with ZipFile(archive, 'w') as package:
            scripts = io.BytesIO()
            mod = ROOT / 'ts4_script'
            with ZipFile(scripts, 'w') as z:
                for source in mod.rglob('*.py'):
                    z.writestr(source.relative_to(mod).as_posix(), source.read_bytes())
            for key in REQUIRED:
                if key.endswith('.ts4script'):
                    value = scripts.getvalue()
                elif key.endswith('.package'):
                    value = b'DBPF'
                elif key.endswith('.exe'):
                    value = b'MZ'
                else:
                    value = b'fixture'
                package.writestr(key, value)
            for source in (ROOT / 'backend/src').glob('*.js'):
                data = source.read_bytes()
                if corrupt_source and source.name == 'server.js':
                    data += b'\n/* fixture mismatch */\n'
                package.writestr('SimPulse/backend/src/' + source.name, data)
            ui = ROOT / 'ui'
            for source in ui.rglob('*'):
                if source.is_file():
                    package.writestr('SimPulse/SimPulseOverlay/ui/' + source.relative_to(ui).as_posix(),
                                     source.read_bytes())
            if extra:
                package.writestr(extra, 'fixture')
        sums.write_text(hashlib.sha256(archive.read_bytes()).hexdigest() + '  ' + archive.name + '\n',
                        encoding='ascii')
        return archive, sums

    def test_accepts_exact_layout(self):
        with tempfile.TemporaryDirectory() as td, redirect_stdout(io.StringIO()):
            verify(*self.make_archive(Path(td)))

    def test_rejects_data_in_release(self):
        with tempfile.TemporaryDirectory() as td:
            with self.assertRaisesRegex(ValueError, 'Release paths differ'):
                verify(*self.make_archive(Path(td), extra='SimPulse/backend/data/simpulse.db'))

    def test_rejects_stale_code_even_with_matching_hash(self):
        with tempfile.TemporaryDirectory() as td:
            with self.assertRaisesRegex(ValueError, 'Release source differs'):
                verify(*self.make_archive(Path(td), corrupt_source=True))

    def test_rejects_incorrect_checksum(self):
        with tempfile.TemporaryDirectory() as td:
            archive, sums = self.make_archive(Path(td))
            sums.write_text('0' * 64 + '  ' + archive.name, encoding='ascii')
            with self.assertRaisesRegex(ValueError, 'SHA-256'):
                verify(archive, sums)
