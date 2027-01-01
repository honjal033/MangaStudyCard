from support import SOURCE
from app import updates
import hashlib
import tempfile
from pathlib import Path
import unittest
from unittest.mock import patch
import zipfile


class UpdateTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.folder = self.root/'Temp/Updates'
        self.folder.mkdir(parents=True)
        self.zip = self.folder/'portable.zip'

    def package(self, extra=()):
        with zipfile.ZipFile(self.zip,'w') as z:
            for name in [*updates.REQUIRED, *extra]:
                z.writestr('MangaStudyCard/'+name, 'new')
        return hashlib.sha256(self.zip.read_bytes()).hexdigest()

    def test_version_and_release_selection(self):
        def release(tag):
            return dict(tag_name=tag,assets=[dict(name=f'MangaStudyCard-{tag[1:]}-windows-x64-portable.zip',
                        digest='sha256:'+'c'*64,size=123,state='uploaded')])
        result = updates.latest([release('v0.1.0-beta.9'), release('v0.1.0-beta.10'),
                                 dict(release('v0.2.0'),draft=True)])
        self.assertEqual(result['tag'],'v0.1.0-beta.10')
        self.assertGreater(updates.version('v0.1.0'), updates.version(result['tag']))

    def test_reject_damage_private_paths_and_dev(self):
        for name in ['Configs/key.json','Source/../Data/db','Runtime/OCR/file','Runtime/Lib/site-packages/unidic_lite/dicdir/sys.dic']:
            with self.assertRaises(ValueError):
                updates.apply(self.root, self.package([name]))
        digest=self.package()
        with self.assertRaises(ValueError):
            updates.apply(self.root,'0'*64)
        (self.root/'AGENTS.md').touch()
        with self.assertRaises(ValueError):
            updates.apply(self.root,digest)

    def test_personal_files_and_backup(self):
        paths=['Data/library/reader.sqlite','Configs/settings.json','Models/custom.gguf',
               'Runtime/Lib/site-packages/unidic_lite/dicdir/sys.dic','OCR/Models/test.pt']
        for name in paths+['MangaStudyCard.exe']:
            file=self.root/name
            file.parent.mkdir(parents=True,exist_ok=True)
            file.write_text('old')
        updates.apply(self.root,self.package())
        self.assertEqual((self.root/'MangaStudyCard.exe').read_text(),'new')
        self.assertEqual((self.folder/'previous/MangaStudyCard.exe').read_text(),'old')
        for name in paths:self.assertEqual((self.root/name).read_text(),'old')

    def test_rollback(self):
        fresh=self.folder/'fresh'
        fresh.mkdir()
        (fresh/'first').write_text('new')
        (fresh/'last').write_text('new')
        (self.root/'first').write_text('old')
        (self.root/'last').mkdir()
        with self.assertRaises(OSError):
            updates.replace_files(self.root, fresh, self.folder/'backup')
        self.assertEqual((self.root/'first').read_text(),'old')

    def test_packed_update_replaces_only_changed_files(self):
        system = self.root/'System'
        folder = system/'Temp/Updates'
        folder.mkdir(parents=True)
        archive = folder/'portable.zip'
        (system/'App.zip').write_bytes(b'old')
        (self.root/updates.PACKED_EXE).write_bytes(b'same')
        with zipfile.ZipFile(archive,'w') as z:
            for name in updates.PACKED_REQUIRED:
                z.writestr('MangaStudyCard/'+name,b'same')
        updates.apply(system,hashlib.sha256(archive.read_bytes()).hexdigest())
        self.assertEqual((system/'App.zip').read_bytes(), b'same')
        self.assertEqual((folder/'previous/System/App.zip').read_bytes(),b'old')
        self.assertFalse((folder/'previous'/updates.PACKED_EXE).exists())
        with zipfile.ZipFile(archive,'w') as z:
            for name in updates.PACKED_REQUIRED | {'System/Data/library/reader.sqlite'}:
                z.writestr('MangaStudyCard/'+name,b'invalid')
        with self.assertRaises(ValueError):
            updates.apply(system,hashlib.sha256(archive.read_bytes()).hexdigest())

    def test_automatic_is_opt_in(self):
        service=updates.Updates(self.root,self.root/'Configs')
        with patch.object(updates.threading,'Thread') as worker:
            service.request('startup')
            worker.assert_not_called()
            service.request('setting',True)
            updates.Updates(self.root,self.root/'Configs').request('startup')
            worker.return_value.start.assert_called_once()


if __name__=='__main__':unittest.main()
