#!/usr/bin/env python3
"""Record daily-context and maintenance publication, preserving earlier snapshots."""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from scripts.publication_evidence import REVIEW, SourceReview, source_pairs

CURRENT = 'artifacts/publication-20261129/source-snapshot.json'
spec = importlib.util.spec_from_file_location('publication_november_27', ROOT / 'scripts/build-publication-20261127.py')
previous = importlib.util.module_from_spec(spec)
spec.loader.exec_module(previous)
REPORTS = [*previous.REPORTS, previous.CURRENT]
ARCHIVES = (*previous.ARCHIVES, previous.CURRENT, 'artifacts/publication-20261127/source-review.json',
    'artifacts/publication-20261127/regeneration.json')
REASONS = {**previous.REASONS,
    'docs/images/expression-pipeline.svg': 'Illustrate current daily context, DFM1 production playback and paired installation.',
    'docs/cleanup-20261128.md': 'Record executed obsolete-artifact retirement and verified current build retention.',
    'docs/daily-companion-integration.md': 'Document shared daily context and the next integration increment.',
    'tests/test-expression-e1-26-audit.py': 'Require the complete optional local build payload before auditing retained binary evidence.',
    'tests/test_storage_continuous_mmap_baseline.py': 'Require complete optional retired migration payloads and readbacks, keeping synthetic coverage active.',
    'tests/test_airboat_role_deployment.py': 'Run paired recovery tests with a pinned public partition table, independent of retired device snapshots.',
    'tests/test_wifi_trial_deployment.py': 'Run installation and Wi-Fi rollback tests with synthetic ESP images and Flash instead of retired private captures.',
}


def products():
    names = set(filter(None, subprocess.check_output(
        ['git', 'ls-files', '--cached', '--others', '--exclude-standard', '-z'], cwd=ROOT,
    ).decode('utf-8').split('\0')))
    # The two generated records exclude themselves to avoid recursive hashes.
    sources = names - {CURRENT, REVIEW}
    digests = {name: hashlib.sha256((ROOT / name).read_bytes()).hexdigest() for name in sorted(sources)}
    reports = []
    for relative in REPORTS:
        raw = (ROOT / relative).read_bytes()
        changes = []
        for name, before in sorted(source_pairs(json.loads(raw))):
            after = digests.get(name)
            if after is None:
                raise ValueError('historical source missing: ' + name)
            if before == after:
                continue
            if name not in REASONS:
                raise ValueError('source change needs explicit review: ' + name)
            changes.append(dict(path=name, before_sha256=before, after_sha256=after, reason=REASONS[name]))
        reports.append(dict(path=relative, sha256=hashlib.sha256(raw).hexdigest(), changes=changes))
    snapshot = dict(schema='deskbot.publication_source_snapshot/v1', edition='PUB-2026-11-29',
        hardware_accessed=False, device_written=False,
        sources=[dict(path=name, sha256=digest) for name, digest in digests.items()],
        historical_files=[dict(path=name, sha256=hashlib.sha256((ROOT / name).read_bytes()).hexdigest()) for name in ARCHIVES])
    review = dict(schema='deskbot.source_review/v1', edition='PUB-2026-11-29',
        historical_reports_rewritten=False, current_report=CURRENT, reports=reports)
    encode = lambda value: (json.dumps(value, indent=2, ensure_ascii=False) + '\n').encode('utf-8')
    return {CURRENT: encode(snapshot), REVIEW: encode(review)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check', action='store_true')
    args = parser.parse_args()
    for relative, raw in products().items():
        path = ROOT / relative
        if args.check:
            if path.read_bytes() != raw:
                raise ValueError('publication source record differs: ' + relative)
        else:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(raw)
    SourceReview()
    print('Publication source records ' + ('checked' if args.check else 'recorded'))


if __name__ == '__main__':
    main()
