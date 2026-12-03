import importlib.util
from pathlib import Path
import tempfile
import unittest

spec = importlib.util.spec_from_file_location('release', Path(__file__).resolve().parents[1] / 'deploy/remote-release.py')
release = importlib.util.module_from_spec(spec)
spec.loader.exec_module(release)


class DeploymentTest(unittest.TestCase):
    def test_only_pinned_dailybrief_image_is_accepted(self):
        image = 'ghcr.io/omnibbfb/dailybrief@sha256:' + 'a' * 64
        self.assertTrue(release.valid_image(image))
        for other in [image.replace('/dailybrief@', '/board-games@'), 'ghcr.io/omnibbfb/dailybrief:latest', image + '; id', None]:
            self.assertFalse(release.valid_image(other))
            self.assertFalse(release.valid_image(other, legacy=True))

    def test_existing_install_can_switch_image_without_changing_compose_identity(self):
        root = Path('/root/docker/main')
        self.assertEqual(release.deployment_project(root, root / 'bbns/deploy/remote-release.py'), 'bbns')
        self.assertEqual(release.deployment_project(root, root / 'dailybrief/deploy/remote-release.py'), 'dailybrief')
        with self.assertRaises(ValueError):
            release.deployment_project(root, root / 'acquire/deploy/remote-release.py')
        old_image = release.LEGACY_IMAGE + '@sha256:' + 'a' * 64
        new_image = release.IMAGE + '@sha256:' + 'b' * 64
        self.assertFalse(release.valid_image(old_image))
        self.assertTrue(release.valid_image(old_image, legacy=True))
        self.assertTrue(release.valid_image(new_image, legacy=True))
        source = f'BBNS_IMAGE={old_image}\nOTHER_IMAGE=retain:1\n'
        updated = release.update_image_env(source, new_image, key='BBNS_IMAGE')
        self.assertEqual(updated, f'BBNS_IMAGE={new_image}\nOTHER_IMAGE=retain:1\n')
        self.assertEqual(release.update_image_env(updated, old_image, key='BBNS_IMAGE'), source)

    def test_only_dailybrief_env_setting_changes(self):
        source = '# shared configuration\nOTHER_IMAGE=retain:1\nDAILYBRIEF_IMAGE=dailybrief:old\nOTHER_SECRET=retained\n'
        expected = source.replace('DAILYBRIEF_IMAGE=dailybrief:old', 'DAILYBRIEF_IMAGE=ghcr.io/omnibbfb/dailybrief@sha256:abc')
        self.assertEqual(release.update_image_env(source, 'ghcr.io/omnibbfb/dailybrief@sha256:abc'), expected)
        for source in ['OTHER_IMAGE=retained\n', 'DAILYBRIEF_IMAGE=old\nexport DAILYBRIEF_IMAGE=another\n']:
            with self.assertRaises(ValueError):
                release.update_image_env(source, 'new')

    def test_task_detection_handles_both_scheduler_versions_and_ignores_idle(self):
        for args in ['node src/scheduler-cli.mjs tick config/scheduler.local.json', 'node /app/src/workflow-cli.mjs tick config/scheduler.local.json']:
            self.assertTrue(release.has_active_tick('COMMAND\n' + args))
        self.assertFalse(release.has_active_tick('COMMAND\nnode tools/container-worker.mjs config/scheduler.local.json'))
        self.assertFalse(release.has_active_tick('node src/scheduler-cli.mjs check'))

    def test_env_update_is_atomic_and_preserves_private_permissions(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / '.env'
            path.write_text('DAILYBRIEF_IMAGE=old\n')
            path.chmod(0o600)
            release.atomic_write(path, 'DAILYBRIEF_IMAGE=new\n')
            self.assertEqual(path.read_text(), 'DAILYBRIEF_IMAGE=new\n')
            self.assertEqual(path.stat().st_mode & 0o777, 0o600)
            self.assertEqual(list(Path(directory).iterdir()), [path])

    def test_snapshot_preserves_private_modes_ownership_and_symlinks(self):
        with tempfile.TemporaryDirectory() as directory:
            source, target = Path(directory) / 'config', Path(directory) / 'snapshot'
            source.mkdir(mode=0o700)
            private = source / 'private.json'
            private.write_text('{"fixture":true}')
            private.chmod(0o600)
            (source / 'link').symlink_to('private.json')
            release.copy_tree_owned(source, target)
            for old in [source, private]:
                new = target / old.relative_to(source)
                self.assertEqual(new.stat().st_uid, old.stat().st_uid)
                self.assertEqual(new.stat().st_gid, old.stat().st_gid)
                self.assertEqual(new.stat().st_mode & 0o777, old.stat().st_mode & 0o777)
            self.assertEqual((target / 'private.json').read_text(), private.read_text())
            self.assertEqual((target / 'link').readlink(), Path('private.json'))


if __name__ == '__main__':
    unittest.main()
