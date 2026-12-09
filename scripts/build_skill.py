"""Validate local links and package the complete standalone skill. No dependencies."""
from pathlib import Path
import hashlib
import json
import re
import unicodedata
from urllib.parse import unquote
import zipfile

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / 'skills' / 'smyslovik-nata'


def heading_ids(text):
    used = {}
    result = set()
    for line in text.splitlines():
        if not re.match(r'^#{1,6} ', line):
            continue
        title = re.sub(r'^#+ ', '', line).strip().lower()
        title = re.sub(r'[`*_~]', '', title)
        title = ''.join(c for c in title if c in '-_ ' or
                        unicodedata.category(c)[0] in 'LN')
        title = title.replace(' ', '-')
        suffix = used.get(title, 0)
        used[title] = suffix + 1
        result.add(title if not suffix else f'{title}-{suffix}')
    return result


def validate():
    entry = SKILL / 'SKILL.md'
    text = entry.read_text(encoding='utf-8')
    assert text.startswith('---\n') and '\n---\n' in text[4:]
    assert re.search(r'^name: smyslovik-nata$', text, re.M)
    assert re.search(r'^description:', text, re.M)
    md_files = list(SKILL.rglob('*.md'))
    graph = {}
    links = 0
    for file in md_files:
        content = file.read_text(encoding='utf-8')
        assert '\ufffd' not in content, f'Invalid UTF-8 content: {file}'
        graph[file.resolve()] = []
        for raw in re.findall(r'\[[^\]]*\]\(([^)]+)\)', content):
            if re.match(r'^[a-z]+:', raw):
                continue
            target, _, fragment = unquote(raw).partition('#')
            resolved = (file.parent / target).resolve() if target else file.resolve()
            assert resolved.is_relative_to(SKILL.resolve()), f'External dependency: {file}: {raw}'
            assert resolved.is_file(), f'Broken file link: {file}: {raw}'
            if fragment and resolved.suffix == '.md':
                assert fragment in heading_ids(resolved.read_text(encoding='utf-8')), f'Broken anchor: {file}: {raw}'
            graph[file.resolve()].append(resolved)
            links += 1
    visited, pending = set(), [entry.resolve()]
    while pending:
        file = pending.pop()
        if file in visited:
            continue
        visited.add(file)
        pending.extend(graph.get(file, []))
    missing = set(graph) - visited
    assert not missing, f'Unreachable knowledge files: {missing}'
    return {'knowledge_files': len(md_files) - 1, 'local_links': links,
            'knowledge_words': sum(len(p.read_text(encoding='utf-8').split())
                                   for p in md_files if p != entry)}


def build():
    report = validate()
    files = sorted(p for p in SKILL.rglob('*') if p.is_file())
    target = ROOT / 'downloads' / 'smyslovik-nata.zip'
    target.parent.mkdir(exist_ok=True)
    with zipfile.ZipFile(target, 'w', zipfile.ZIP_DEFLATED) as archive:
        for file in files:
            # Stable archive: identical input contents produce identical bytes.
            info = zipfile.ZipInfo(file.relative_to(SKILL.parent).as_posix(), (2026, 12, 9, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o100644 << 16
            archive.writestr(info, file.read_bytes())
    with zipfile.ZipFile(target) as archive:
        assert archive.testzip() is None
        assert set(archive.namelist()) == {p.relative_to(SKILL.parent).as_posix() for p in files}
        for file in files:
            assert archive.read(file.relative_to(SKILL.parent).as_posix()) == file.read_bytes()
    report.update({'archive_files': len(files), 'archive_bytes': target.stat().st_size,
                   'archive_sha256': hashlib.sha256(target.read_bytes()).hexdigest()})
    print(json.dumps(report, ensure_ascii=False))


if __name__ == '__main__':
    build()
