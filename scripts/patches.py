#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Manage ordered RMX2061 patches in a pinned Android checkout."""
import argparse
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile

from manifest import ROOT, validate


def load_series(directory, pins):
    """Return project -> [normal patches, diagnostic patches]."""
    groups, seen = {}, set()
    for series in sorted(directory.rglob('series')):
        rel = series.parent.relative_to(directory)
        diag = rel.parts[:1] == ('diagnostics',)
        project = rel.relative_to('diagnostics').as_posix() if diag else rel.as_posix()
        if project not in pins or series.is_symlink():
            raise ValueError(f'Unexpected series: {series}')
        files = groups.setdefault(project, ([], []))[int(diag)]
        for raw in series.read_text().splitlines():
            name = raw.partition('#')[0].strip()
            if not name:
                continue
            path = series.parent / name
            if (not re.fullmatch(r'[0-9]{4}-[a-z0-9-]+\.patch', name) or path in seen
                    or not path.is_file() or path.is_symlink()):
                raise ValueError(f'Invalid, missing or duplicate entry: {path}')
            if not git(ROOT, 'apply', '--numstat', str(path.resolve())):
                raise ValueError(f'No changes in {path}')
            seen.add(path)
            files.append(path.resolve())
        if not files:
            raise ValueError(f'Empty series: {series}')
    orphaned = set(directory.rglob('*.patch')) - seen
    if not groups or orphaned:
        raise ValueError(f'Missing series or unlisted patches: {sorted(orphaned)}')
    return groups


def git(repo, *args, env=None):
    return subprocess.check_output(['git', '-C', str(repo), *args], env=env, text=True).strip()


def matches(repo, env):
    # Compare against the temporary index. Also catch files removed by a patch
    # that someone has since restored or edited outside Git.
    result = subprocess.run(['git', '-C', str(repo), 'diff', '--quiet', '--no-ext-diff'], env=env)
    if result.returncode not in (0, 1):
        raise ValueError(f'Cannot compare worktree: {repo}')
    return result.returncode == 0 and not git(repo, 'ls-files', '--others', '--exclude-standard', env=env)


def plan(repo, pin, groups, action, diagnostics):
    """Simulate all series in a disposable index before changing any checkout."""
    if Path(git(repo, 'rev-parse', '--show-toplevel')).resolve() != repo:
        raise ValueError(f'Expected a separate worktree at {repo}')
    if git(repo, 'rev-parse', 'HEAD') != pin:
        raise ValueError(f'Wrong HEAD at {repo}; expected {pin}')
    if git(repo, 'diff', '--cached', '--name-only', 'HEAD'):
        raise ValueError(f'Staged changes in {repo}; preserve them first')
    normal, extra = groups
    paths = normal + extra
    with tempfile.TemporaryDirectory() as tmp:
        # Preserve skip-worktree bits in sparse checkouts. The real index is
        # clean relative to HEAD and is never used as the patch destination.
        index = Path(tmp) / 'index'
        shutil.copyfile(repo / git(repo, 'rev-parse', '--git-path', 'index'), index)
        env = dict(os.environ, GIT_INDEX_FILE=str(index))
        current = 0 if matches(repo, env) else None
        for i, patch in enumerate(paths, 1):
            git(repo, 'apply', '--cached', '--whitespace=nowarn', str(patch), env=env)
            if current is None and i in (len(normal), len(paths)) and matches(repo, env):
                current = i
        for patch in reversed(paths):
            git(repo, 'apply', '--cached', '-R', '--whitespace=nowarn', str(patch), env=env)
        if git(repo, 'write-tree', env=env) != git(repo, 'rev-parse', 'HEAD^{tree}'):
            raise ValueError(f'Patch round-trip failed: {repo}')
    if current is None:
        raise ValueError(f'Unexpected edits or incomplete series at {repo}; refusing to overwrite')
    state = 'clean' if not current else ('normal' if current == len(normal) else 'diagnostic')
    print(f'{repo}: {state} ({len(normal)} normal, {len(extra)} diagnostic)')
    if action == 'apply':
        target = len(paths) if diagnostics else len(normal)
        if current > target:
            raise ValueError('Run revert --diagnostics before a normal build')
    elif action == 'revert':
        target = min(current, len(normal)) if diagnostics else 0
    else:
        return []
    if target < current:
        return [(repo, patch, True) for patch in reversed(paths[target:current])]
    return [(repo, patch, False) for patch in paths[current:target]]


def change(repo, patch, reverse):
    git(repo, 'apply', '--whitespace=nowarn', *(['-R'] if reverse else []), str(patch))


def manage(src, pins, groups, action, diagnostics=False):
    steps = []
    for project in sorted(groups, reverse=action == 'revert'):
        repo = src / project
        if repo.resolve() != repo:
            raise ValueError(f'Unexpected symlink in project path: {repo}')
        steps.extend(plan(repo, pins[project], groups[project], action, diagnostics))
    done = []
    try:
        for step in steps:
            change(*step)
            done.append(step)
    except (OSError, subprocess.CalledProcessError, KeyboardInterrupt):
        for repo, patch, reverse in reversed(done):
            change(repo, patch, not reverse)
        raise
    if steps:
        print(f'{action}: {len(steps)} patches')


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('action', choices=['validate', 'status', 'check', 'apply', 'revert'])
    cli.add_argument('source', nargs='?', type=Path)
    cli.add_argument('--diagnostics', action='store_true', help='Include on apply, remove only diagnostics on revert')
    args = cli.parse_args()
    try:
        pins = validate()
        groups = load_series(ROOT / 'patches', pins)
        if args.action == 'validate':
            print(f'Validated manifests and patch lists for {len(groups)} projects')
        elif args.source:
            manage(args.source.resolve(), pins, groups, args.action, args.diagnostics)
        else:
            cli.error('Supply the Android checkout path')
    except (ValueError, OSError, subprocess.CalledProcessError) as exc:
        cli.exit(1, f'{exc}\n')
