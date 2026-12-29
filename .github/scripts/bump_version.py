#!/usr/bin/env python3
"""Synchronize SiEPIC release versions without importing KLayout."""
import argparse
import json
import re
import subprocess
import tomllib
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path

CONFIG = {
    'tools': ('klayout_dot_config/python', 'klayout_dot_config/grain.xml',
              'klayout_dot_config/python/SiEPIC/__init__.py'),
    'pdk': ('klayout', 'klayout/grain.xml', None),
}
SEMVER = re.compile(r'v?(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)')
TOML_VERSION = r'(?m)^([ \t]*version[ \t]*=[ \t]*["\x27])([^"\x27\r\n]+)(["\x27])'
# Only match the package version, not the dependency versions.
XML_VERSION = r'(<salt-grain>\s*<name>[^<]+</name>\s*<version>)([^<]+)(</version>)'
INIT_VERSION = r'(?m)^([ \t]*__version__[ \t]*=[ \t]*["\x27])([^"\x27\r\n]+)(["\x27])'


def parse(value):
    match = SEMVER.fullmatch(value)
    return tuple(map(int, match.groups())) if match else None


def required(value):
    result = parse(value)
    if result is None:
        raise ValueError(f'Expected a three-part release version, got {value!r}')
    return result


def render(version):
    return '.'.join(map(str, version))


def bump(version, kind):
    major, minor, patch = version
    return {'major': (major + 1, 0, 0), 'minor': (major, minor + 1, 0),
            'patch': (major, minor, patch + 1)}[kind]


def read_versions(repo):
    package_dir, grain, init = CONFIG[repo]
    project_file = Path(package_dir) / 'pyproject.toml'
    project = tomllib.loads(project_file.read_text(encoding='utf-8'))['project']
    root = ET.parse(grain).getroot()
    if root.tag != 'salt-grain' or len(root.findall('version')) != 1:
        raise ValueError(f'Expected exactly one package version in {grain}')
    fields = [(project_file, TOML_VERSION, project['version']),
              (Path(grain), XML_VERSION, root.findtext('version'))]
    if init:
        path = Path(init)
        matches = list(re.finditer(INIT_VERSION, path.read_text(encoding='utf-8')))
        if len(matches) != 1:
            raise ValueError(f'Expected exactly one __version__ in {path}')
        fields.append((path, INIT_VERSION, matches[0].group(2)))
    for path, _, version in fields:
        required(version)
    return project['name'], fields


def pypi_versions(name):
    request = urllib.request.Request(f'https://pypi.org/pypi/{name}/json',
                                     headers={'User-Agent': 'SiEPIC-release-automation/1.0'})
    with urllib.request.urlopen(request, timeout=30) as response:
        releases = json.load(response)['releases']
    return [v for v in releases if parse(v)]


def remote_tags():
    """List remote tag names without fetching historical Git objects."""
    refs = subprocess.check_output(
        ['git', 'ls-remote', '--tags', '--refs', 'origin'],
        text=True, timeout=60,
    )
    prefix = 'refs/tags/'
    tags = []
    for line in refs.splitlines():
        _, ref = line.split('\t', 1)
        if not ref.startswith(prefix):
            raise ValueError(f'Unexpected tag ref: {ref}')
        tags.append(ref[len(prefix):])
    return tags


def next_version(fields, tags, published, kind, latest_release):
    # Historical Git tags can belong to a different numbering scheme.
    # Only the latest published GitHub release, current metadata and actual
    # PyPI releases establish the version baseline. Every tag remains reserved.
    known = [required(field[2]) for field in fields]
    known.append(required(latest_release))
    known.extend(v for name in published if (v := parse(name)) is not None)
    reserved = {v for name in tags if (v := parse(name)) is not None}
    candidate = bump(max(known), kind)
    while candidate in reserved:
        if kind != 'patch':
            raise ValueError(f'v{render(candidate)} is already tagged; refusing to skip a {kind} version')
        candidate = bump(candidate, 'patch')
    return render(candidate)


def update(fields, version):
    required(version)
    edits = []
    for path, pattern, old in fields:
        text = path.read_bytes().decode('utf-8')
        matches = list(re.finditer(pattern, text))
        if len(matches) != 1 or matches[0].group(2) != old:
            raise ValueError(f'Expected exactly one version declaration in {path}')
        new = re.sub(pattern, lambda m: m[1] + version + m[3], text)
        edits.append((path, new))
    for path, text in edits:
        path.write_bytes(text.encode('utf-8'))


def check(repo, tag):
    expected = render(required(tag))
    _, fields = read_versions(repo)
    for path, _, actual in fields:
        if actual != expected:
            raise ValueError(f'{path}: {actual} does not match {tag}')
    return expected


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--repo', required=True, choices=CONFIG)
    commands = parser.add_subparsers(dest='command', required=True)
    new = commands.add_parser('bump')
    new.add_argument('--kind', choices=['patch', 'minor', 'major'], required=True)
    new.add_argument('--preview', action='store_true')
    new.add_argument('--latest-release', required=True, help='Latest published GitHub release tag')
    verify = commands.add_parser('check')
    verify.add_argument('--tag', required=True)
    args = parser.parse_args()
    if args.command == 'check':
        print(check(args.repo, args.tag))
        return
    name, fields = read_versions(args.repo)
    tags = remote_tags()
    # Fail closed if PyPI is unavailable; do not guess a version.
    version = next_version(fields, tags, pypi_versions(name), args.kind, args.latest_release)
    if not args.preview:
        update(fields, version)
        check(args.repo, version)
    print(version)


if __name__ == '__main__':
    main()
