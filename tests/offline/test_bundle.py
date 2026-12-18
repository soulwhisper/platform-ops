"""Disconnected coverage for profile selection, lock binding and archive safety."""

import io
from pathlib import Path
import tarfile
import tempfile
import unittest
from zipfile import ZipFile

import fastjsonschema

from scripts.offline import bundle


CATALOG = bundle.profile_map({'argocd': ['argoproj/server:v1'], 'test': [],
                              'observe': ['prom/prometheus:v3', 'redis:7'], 'identity': ['redis:7']})


class SchemaTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        def validator(name):
            path = bundle.ROOT / 'schemas' / f'{name}.schema.json'
            return staticmethod(fastjsonschema.compile(bundle.parse(path.read_text())))

        cls.profile = validator('profile')
        cls.manifest = validator('offline-manifest')

    def test_namespace_and_release_limits(self):
        self.profile({'a' * 53: {'namespace': 'n' * 63}})
        for name, namespace in [('a' * 54, 'ns'), ('app', 'n' * 64)]:
            with self.subTest(name=name, namespace=namespace), self.assertRaises(fastjsonschema.JsonSchemaException):
                self.profile({name: {'namespace': namespace}})

    def test_catalog_and_lock_image_references(self):
        pin = '@sha256:' + 'a' * 64
        lock = {
            'version': 2, 'public_release': 'platform-ops-v1.0.0', 'public_sha256': 'a' * 64,
            'public_files_sha256': 'b' * 64, 'controller_arch': 'amd64', 'workload_arches': ['amd64'],
            'mode': 'minimal', 'requested': [], 'profiles': [], 'inventory': None,
            'images': {}, 'oci': {}, 'indexes': {}, 'tools': {'offline/tools/just': 'c' * 64},
        }

        def profile(ref):
            self.profile({'app': {'namespace': 'ns', 'images': [ref]}})

        def manifest(ref):
            self.manifest(dict(lock, extra_images=[ref]))

        for ref in ('redis:7', 'org/app:v2', 'docker.io/redis:7', 'localhost/app' + pin,
                    'registry:5000/team/app__test--1:v2' + pin, 'example.org/app:latest' + pin,
                    'example.org/app:' + 'a' * 128):
            with self.subTest(ref=ref):
                profile(ref)
                normalized = bundle.image_ref(ref)
                manifest(normalized)
                if normalized != ref:
                    with self.assertRaises(fastjsonschema.JsonSchemaException):
                        manifest(ref)

        for ref in ('example.org/app', 'example.org/app:latest', 'example.org/app:' + 'a' * 129,
                    'example.org/app' + pin[:-1], 'example.org/app:' + pin, 'example.org/app:-bad',
                    'example..org/app:v1', 'example.org:port/app:v1', 'bad_host.org/app:v1',
                    'example.org/a//b:v1', 'example.org/a/../b:v1', 'example.org/a/_bad:v1',
                    'example.org/a-/b:v1', 'example.org/a...b:v1', 'docker.io/-bad:v1'):
            with self.subTest(ref=ref):
                with self.assertRaises(ValueError):
                    bundle.image_ref(ref)
                for validate in (profile, manifest):
                    with self.assertRaises(fastjsonschema.JsonSchemaException):
                        validate(ref)


class SelectionTests(unittest.TestCase):
    def test_standard_adds_argocd_without_expanding_site_bindings(self):
        site = bundle.profile_map({'observe': ['registry.example.org/collector:17']})
        groups = bundle.selection(CATALOG, 'standard', ['test'], site)
        self.assertEqual(groups, {'argocd': {'docker.io/argoproj/server:v1'}, 'test': set(),
                                  'observe': {'registry.example.org/collector:17'}})

    def test_minimal_existing_argocd_does_not_ship_server_images(self):
        groups = bundle.selection(CATALOG, 'minimal', [], {'argocd': []})
        self.assertEqual(groups, {'argocd': set()})
        self.assertEqual(bundle.selection(CATALOG, 'minimal', [], {}), {})

    def test_full_deduplicates_shared_images_without_losing_owners(self):
        groups = bundle.selection(CATALOG, 'full', [], None)
        self.assertEqual(bundle.all_images(groups), {
            'docker.io/library/redis:7', 'docker.io/prom/prometheus:v3', 'docker.io/argoproj/server:v1'})
        self.assertEqual(groups['identity'] & groups['observe'], {'docker.io/library/redis:7'})

    def test_extension_requires_known_explicit_scope(self):
        for roles, inventory in [([], None), (['missing'], None), (['identity'], {'test': []})]:
            with self.subTest(roles=roles), self.assertRaises(ValueError):
                bundle.selection(CATALOG, 'selected', roles, inventory)

    def test_rejects_ambiguous_inventory(self):
        for data in ('{"test": [], "test": ["redis:7"]}', '{"../test": []}', '{"test": ["redis:latest"]}'):
            with self.subTest(data=data), self.assertRaises(ValueError):
                bundle.profile_map(bundle.parse(data))

    def test_inventory_rejects_role_change_even_when_image_is_globally_available(self):
        lock = {'inventory': {'observe': [], 'identity': ['docker.io/library/redis:7']},
                'profiles': ['identity', 'observe']}
        with self.assertRaisesRegex(ValueError, 'not covered'):
            bundle.check_inventory(lock, '{"observe": ["redis:7"]}')
        with self.assertRaisesRegex(ValueError, 'differs'):
            bundle.check_inventory(lock, '{"identity": ["redis:7"]}', exact=True)


class ExtensionTests(unittest.TestCase):
    def setUp(self):
        self.files = {
            '.mise.toml': b'[tools]\n',
            'scripts/offline/assets.json': bundle.encode({
                'tools/argocd': {'url': 'https://example.org/argocd', 'profile': 'argocd', 'amd64': 'a' * 64},
                'tools/kyverno': {'url': 'https://example.org/kyverno', 'profile': 'test', 'amd64': 'b' * 64},
                'wheels/base-1-py3-none-any.whl': {'amd64': 'c' * 64},
            }),
        }
        self.lock = {
            'version': 2, 'public_release': 'platform-ops-v1.0.0', 'public_sha256': 'd' * 64,
            'public_files_sha256': 'e' * 64, 'controller_arch': 'amd64', 'workload_arches': ['arm64'],
            'mode': 'selected', 'requested': ['test'], 'profiles': ['test'], 'inventory': None,
            'extra_images': [], 'images': {}, 'oci': {}, 'indexes': {},
            'tools': {'offline/tools/kyverno': 'b' * 64, 'offline/wheels/base-1-py3-none-any.whl': 'c' * 64},
        }
        tools = bundle.assets(self.opener, 'amd64', ['test'])
        for name, data in bundle.profile_files(self.lock, {'test': set()}, tools):
            self.lock['indexes'][name] = bundle.sha256(data)

    def opener(self, name):
        return io.BytesIO(self.files[name])

    def pins(self, public_sha='d' * 64):
        self.files[bundle.MANIFEST] = bundle.encode(self.lock)
        return bundle.payload_pins(self.opener, 'platform-ops-v1.0.0', CATALOG, public_sha, 'e' * 64)

    def test_tool_only_payload_has_no_oci_or_unrequested_cli(self):
        self.assertEqual(set(self.pins()), {bundle.MANIFEST, 'offline/profiles/test.json',
                                           'offline/tools/kyverno', 'offline/wheels/base-1-py3-none-any.whl'})

    def test_same_version_different_public_zip_rejected(self):
        with self.assertRaisesRegex(ValueError, 'different public ZIP'):
            self.pins('f' * 64)

    def test_rehashed_index_cannot_change_profile_membership(self):
        self.lock['indexes']['offline/profiles/test.json'] = bundle.sha256(b'{"images":{},"tools":{}}')
        with self.assertRaisesRegex(ValueError, 'profile indexes'):
            self.pins()

    def test_cannot_omit_mandatory_wheel(self):
        del self.lock['tools']['offline/wheels/base-1-py3-none-any.whl']
        with self.assertRaisesRegex(ValueError, 'tool pins'):
            self.pins()

    def test_cannot_drop_inventory_reference_from_lock(self):
        self.lock['inventory'] = {'test': ['docker.io/library/redis:7']}
        with self.assertRaisesRegex(ValueError, 'missing image references'):
            self.pins()


class ArchiveTests(unittest.TestCase):
    def test_rejects_conflicting_file_and_directory(self):
        with ZipFile(io.BytesIO(), 'w') as archive:
            archive.writestr('platform-ops-v1.0.0/offline', b'')
            archive.writestr('platform-ops-v1.0.0/offline/manifest.json', b'{}')
            with self.assertRaisesRegex(ValueError, 'file used as directory'):
                bundle.members(archive)

    def test_tool_tar_cannot_redirect_binary_to_symlink(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'tool.tar.gz'
            with tarfile.open(path, 'w:gz') as archive:
                link = tarfile.TarInfo('./bin/tool')
                link.type = tarfile.SYMTYPE
                link.linkname = '../../outside'
                archive.addfile(link)
            with self.assertRaisesRegex(ValueError, 'regular binary'):
                bundle.extract_binary(path, 'bin/tool', Path(directory) / 'tool')

    def test_oci_declared_architecture_must_match_config(self):
        files = {}

        def blob(data):
            encoded = bundle.encode(data)
            sha = bundle.sha256(encoded)
            files[f'{bundle.LAYOUT}/blobs/sha256/{sha}'] = encoded
            return {'digest': 'sha256:' + sha}

        config = blob({'os': 'linux', 'architecture': 'amd64'})
        manifest = blob({'config': config, 'layers': []})
        manifest['platform'] = {'os': 'linux', 'architecture': 'arm64'}
        manifest['annotations'] = {'org.opencontainers.image.ref.name': manifest['digest'][7:]}
        files[bundle.OCI_METADATA[0]] = bundle.encode({'imageLayoutVersion': '1.0.0'})
        files[bundle.OCI_METADATA[1]] = bundle.encode({'manifests': [manifest]})
        with self.assertRaisesRegex(ValueError, 'Missing Linux architectures'):
            bundle.image_pins(lambda name: io.BytesIO(files[name]), {'redis:7': manifest['digest']}, {'arm64'})
