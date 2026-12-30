"""shshd-runtime (audit BLD-3, STR-5 and group K, 2026-12-28): what the repository says about itself, kept in agreement."""
import ast
from pathlib import Path
import re
import unittest

from tools.components import check_versions

ROOT = Path(__file__).resolve().parents[1]


class VersionTests(unittest.TestCase):
    """The version is written by hand in many places for a release (MAINTAINERS.md, "Release maintenance")."""

    def test_every_place_that_names_the_version_agrees(self):
        version = check_versions(ROOT)                  # (the seven pyproject.toml files)

        def found(path, pattern, count):
            versions = re.findall(pattern, (ROOT / path).read_text(encoding='utf-8'))
            self.assertGreaterEqual(len(versions), count, path)
            self.assertEqual(set(versions), {version}, path)
        found('packages/player/src/exp_runtime/desktop_pause_hd.py', r"(?m)^VERSION = '([^']+)'", 1)
        found('ios/EXPRuntime.xcodeproj/project.pbxproj', r'MARKETING_VERSION = ([^;]+);', 2)
        found('RELEASE.md', r'\A# SHSHD Runtime v(\S+)', 1)
        found('docs/DISTRIBUTION.md', r"describe this fork's \*\*v([^*]+)\*\*", 1)
        for path in ('README.md', 'docs/SDK.md', 'docs/CREATOR.md', 'docs/MCP.md'):
            found(path, r'shshd-runtime[\w-]*(?:\[[\w,-]+\])?==([\d.]+\d)', 2)
        for path in ['pyproject.toml', *(f'packages/{name}/pyproject.toml' for name in PackageBorderTests.ORDER[1:])]:
            found(path, r'shshd-runtime[\w-]*(?:\[[\w,-]+\])?==([\d.]+\d)', 1)


class DocumentLinkTests(unittest.TestCase):
    @staticmethod
    def text(path):
        text = path.read_text(encoding='utf-8')
        if path.name == 'CHANGELOG.md':                 # (a released version's entries keep the links they had)
            text = '\n## '.join(text.split('\n## ')[:2])
        return re.sub(r'`[^`\n]*`', lambda code: code.group().strip('`').replace('](', ''), re.sub(r'```.*?```', '', text, flags=re.S))

    def anchors(self, path):
        names, counts = set(re.findall(r'<a id="([^"]+)"', path.read_text(encoding='utf-8'))), {}
        for heading in re.findall(r'(?m)^#+ (.*)$', self.text(path)):
            plain = re.sub(r'\[([^\]]*)\]\([^)]*\)', r'\1', heading.strip()).lower()
            name = re.sub(r'[^\w\- ]', '', plain).replace(' ', '-')
            counts[name] = counts.get(name, -1) + 1
            names.add(f'{name}-{counts[name]}' if counts[name] else name)
        return names

    def test_every_link_between_the_documents_leads_somewhere(self):
        broken, known = [], {}
        for path in sorted([*ROOT.glob('*.md'), *(ROOT / 'docs').glob('*.md')]):
            for link in re.findall(r'\]\(([^)\s]+)\)', self.text(path)):
                if re.match(r'\w+:', link):
                    continue
                file, _, anchor = link.partition('#')
                target = (path.parent / file).resolve() if file else path
                if not target.exists():
                    broken.append(f'{path.name}: {link} (no such file)')
                elif anchor and target.suffix == '.md':
                    if target not in known:
                        known[target] = self.anchors(target)
                    if anchor not in known[target]:
                        broken.append(f'{path.name}: {link} (no such heading)')
        self.assertEqual(broken, [])


class PackageBorderTests(unittest.TestCase):
    """The six packages share one namespace, so nothing else tells which way an import may point: formats, then the engine,
    then the games, then the player, then the Creator. What points up today is listed; a new one needs a reason."""
    ORDER = ('formats', 'engine', 'shs', 'cod', 'player', 'creator')
    UPWARD = {
        'choice': 'vector_text',
        'cli': 'application content menu runtime trace vm',
        'content': 'cod.assets cod.hd_art cod.profile shs shs.builtin_episode shs.content shs.ios_assets',
        'content_routing': 'cod.episodes',
        'dialogue': 'cod.profile hd_layout vector_text',
        'fonts': 'ios_fonts',
        'menu_assets': 'cod.assets games',
        'relationships': 'shs.relationships',
        'runtime': 'shs.services shs.survey',
        'shs.desktop_football': 'desktop_pause graphics',
        'shs.desktop_grid': 'desktop_dialogue desktop_pause graphics projection',
        'shs.desktop_minigame': 'graphics'}

    def test_no_new_import_points_up(self):
        homes, trees = {}, {}
        for package in self.ORDER:
            base = ROOT / 'packages' / package / 'src' / 'exp_runtime'
            for path in base.rglob('*.py'):
                parts = path.relative_to(base).with_suffix('').parts
                module = '.'.join(parts[:-1] if parts[-1] == '__init__' else parts)
                homes[module], trees[module] = package, (path, ast.parse(path.read_text(encoding='utf-8')))
        upward = set()
        for module, (path, tree) in trees.items():
            within = module.split('.') if path.name == '__init__.py' else module.split('.')[:-1]
            for node in ast.walk(tree):
                if isinstance(node, ast.ImportFrom):
                    if node.level:
                        base = within[:len(within) - node.level + 1]
                    elif (node.module or '').split('.')[0] == 'exp_runtime':
                        base = []
                    else:
                        continue
                    name = [*base, *[part for part in (node.module or '').split('.') if part and part != 'exp_runtime']]
                    targets = ['.'.join([*name, alias.name]) for alias in node.names] + ['.'.join(name)]
                elif isinstance(node, ast.Import):
                    targets = [alias.name.removeprefix('exp_runtime.') for alias in node.names
                               if alias.name.startswith('exp_runtime.')]
                else:
                    continue
                for target in targets:
                    if target in homes and self.ORDER.index(homes[target]) > self.ORDER.index(homes[module]) \
                            and {homes[target], homes[module]} != {'shs', 'cod'}:
                        upward.add((module, target))
        listed = {(module, target) for module, targets in self.UPWARD.items() for target in targets.split()}
        self.assertEqual(sorted(upward - listed), [])
        self.assertEqual(sorted(listed - upward), [], 'no longer there: take it off the list')


if __name__ == '__main__':
    unittest.main()
