"""Replay the published privacy projection; never obtain or replace model observations."""
from __future__ import annotations

import csv
import hashlib
import json
import re
import runpy
import socket
import sys
import unicodedata
from pathlib import Path, PurePosixPath
from typing import cast

sys.dont_write_bytecode = True
STUDY = Path(__file__).resolve().parent
ROOT = STUDY.parents[3]
DATA = STUDY / 'public-data'
MAX_FILES = 256
MAX_MEMBER_BYTES = 8 * 1024 * 1024
MAX_TOTAL_BYTES = 64 * 1024 * 1024
FORBIDDEN = (
    ('private_home', re.compile(rb'/(?:home|Users)/[A-Za-z0-9_.-]+/')),
    ('provider_record_id', re.compile(rb'\b(?:gen-|resp_|msg_|rs_)[A-Za-z0-9_-]{16,}')),
    ('account_identifier', re.compile(rb'\b(?:user_|acct_|org-|proj_)[A-Za-z0-9_-]{12,}')),
    ('credential_pattern', re.compile(rb'\b(?:sk-(?:proj-|or-v1-)?[A-Za-z0-9_-]{20,}|ghp_[A-Za-z0-9]{20,}|xox[baprs]-[A-Za-z0-9-]{12,})')),
    ('private_key', re.compile(rb'-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----')),
    ('email', re.compile(rb'\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b')),
)


def validate_names(names: list[str]) -> None:
    if len(names) != len(set(names)) or len(names) > MAX_FILES:
        raise ValueError('duplicate_or_excessive_members')
    keys: set[str] = set()
    for name in names:
        path = PurePosixPath(name)
        if (not name or '\\' in name or path.is_absolute() or ':' in name
                or any(part in ('', '.', '..') for part in name.split('/'))):
            raise ValueError('unsafe_member_path')
        key = unicodedata.normalize('NFC', name).casefold()
        if key in keys:
            raise ValueError('normalized_name_collision')
        keys.add(key)
    for key in keys:
        if any('/'.join(key.split('/')[:i]) in keys for i in range(1, len(key.split('/')))):
            raise ValueError('file_directory_collision')


def scan(data: bytes) -> list[str]:
    return [name for name, expression in FORBIDDEN if expression.search(data)]


def verify_inventory() -> dict[str, object]:
    manifest_path = DATA / 'manifest.json'
    assert not manifest_path.is_symlink() and manifest_path.stat().st_size <= MAX_MEMBER_BYTES
    manifest = json.loads(manifest_path.read_text())
    entries = manifest['files']
    names = [entry['path'] for entry in entries]
    validate_names(names)
    prefix = STUDY.relative_to(ROOT).as_posix() + '/'
    shared = STUDY.parent.relative_to(ROOT).as_posix() + '/'
    expected = {prefix + name for name in (
        'study_references.py', 'study_cases.py', 'study_packets.py', 'study_reports.py',
        'study_launcher.py', 'study_judging.py', 'study_analysis.py', 'public_replay.py',
        'results.json', 'panels.csv', 'reports.csv', 'figures/plot.py',
        'figures/correct-case-decisions.svg',
        'public-data/observations.jsonl', 'public-data/judge-summary.json',
        'public-data/provenance.json', 'public-data/report-consistency.json',
    )}
    expected.update(shared + name for name in (
        'specialist-review-judge-contract-v2/contract.py',
        'specialist-review/supplements/measurement-validity/controls.py',
        'specialist-review/evidence/cases.py', 'specialist-review/evidence/scoring.py',
        'specialist-review/evidence/transport.py',
    ))
    expected.add('scripts/figure_svg.py')
    expected.update(prefix + f'public-data/judge/{kind}-{i:03d}.{extension}'
                    for i in range(25) for kind, extension in (('request', 'json'), ('response', 'txt')))
    assert set(names) == expected, 'unexpected_input_manifest'
    data_prefix = DATA.relative_to(ROOT).as_posix() + '/'
    expected_data = {name for name in names if name.startswith(data_prefix)}
    actual_data = {p.relative_to(ROOT).as_posix() for p in DATA.rglob('*') if p.is_file() and p != manifest_path}
    assert actual_data == expected_data, 'missing_or_extra_data_member'
    total = 0
    for entry in entries:
        path = ROOT / entry['path']
        assert path.resolve() == path and path.is_file(), 'symlink_or_nonregular_input'
        size = path.stat().st_size
        assert size == entry['bytes'] and size <= MAX_MEMBER_BYTES, 'member_size'
        total += size
        assert total <= MAX_TOTAL_BYTES, 'total_size'
        raw = path.read_bytes()
        assert hashlib.sha256(raw).hexdigest() == entry['sha256'], 'input_hash'
        assert not scan(raw), 'privacy_pattern:' + entry['path']
    assert not scan(manifest_path.read_bytes()), 'manifest_privacy_pattern'
    return {'verified_inputs': len(entries), 'payload_bytes': total, 'privacy_pattern_matches': 0}


def replay() -> dict[str, object]:
    sys.path[:0] = [str(ROOT), str(STUDY)]
    import study_analysis as analysis
    import study_cases as cases
    import study_judging as judging
    import study_launcher as launcher
    import study_packets as packets
    import study_reports as reports
    from transport import JSON, Object, canonical

    observations: list[launcher.Observation] = []
    exported = [json.loads(line) for line in (DATA / 'observations.jsonl').read_text().splitlines()]
    positions = packets.schedule()
    assert len(exported) == len(positions) == 384
    for item, position in zip(exported, positions, strict=True):
        assert item['position'] == position.record(), 'position_or_prompt_binding'
        report = reports.report(cast(Object, item['response_projection'])) if item['response_projection'] is not None else None
        assert item['parsed_report'] == (report.record() if report else None), 'report_parse_changed'
        identity = None
        if item['identity_summary'] is not None:
            data = dict(item['identity_summary'])
            fingerprint = data.pop('generation_fingerprint')
            assert re.fullmatch(r'[0-9a-f]{64}', fingerprint)
            # This value is explicitly a pseudonym, never a provider ID or renewed transport attestation.
            identity = reports.Identity(generation_id='export-pseudonym:' + fingerprint, **data)
        assert (report is None) == (identity is None) == (item['state'] == 'missing')
        assert report is None or report.status == item['state']
        observations.append(launcher.Observation(position, item['state'], item['missing_reason'], report,
                                               identity, item['elapsed_seconds']))
    batches, queue = judging.queue_value(observations)
    assert len(batches) == 25 and queue['claims'] == 192
    judged: dict[str, cases.contract.Assessment] = {}
    for number, batch in enumerate(batches):
        request = cast(Object, json.loads((DATA / f'judge/request-{number:03d}.json').read_text()))
        text = (DATA / f'judge/response-{number:03d}.txt').read_text()
        for assessment in cases.contract.assess(batch, text, request):
            assert assessment.binding not in judged
            judged[assessment.binding] = assessment
    expected = cast(Object, json.loads((STUDY / 'results.json').read_text()))
    summary = cast(Object, json.loads((DATA / 'judge-summary.json').read_text()))
    # Accounting and transport-attestation metadata are carried from the checked original,
    # not re-attested from this privacy-reduced export.
    actual = analysis.analyze(observations, judged, summary, cast(Object, expected['money']))
    assert canonical(actual) == canonical(expected), 'projected_analysis_mismatch'
    assert all(a.outcome not in {cases.contract.Outcome.MISSING, cases.contract.Outcome.CONTRACT_ERROR}
               for a in judged.values())
    with (STUDY / 'reports.csv').open(newline='') as stream:
        rows = list(csv.DictReader(stream))
    assert len(rows) == len(observations)
    for row, observed in zip(rows, observations, strict=True):
        assert int(row['position']) == observed.position.index
        assert row['state'] == observed.state
        assert row['invalid_report_reason'] == str(observed.report.reason if observed.report and observed.report.reason is not None else 'unknown')
        assert row['raw_verdict'] == str(observed.report.raw_verdict if observed.report and observed.report.raw_verdict is not None else 'unknown')
        assert int(row['findings_from_valid_report']) == (len(observed.report.findings) if observed.report else 0)
    panels = analysis.panels(observations, judged)
    with (STUDY / 'panels.csv').open(newline='') as stream:
        panel_rows = list(csv.DictReader(stream))
    assert len(panels) == len(panel_rows) == 96
    for row, panel in zip(panel_rows, panels, strict=True):
        assert (row['model'], row['case'], row['version'], row['arm']) == (panel.model, panel.pair, 'repaired' if panel.repaired else 'faulty', panel.arm)
        for column, demonstrated, credited in (
            ('full_recognition', False, {analysis.FULL}), ('full_demonstration', True, {analysis.FULL}),
            ('recognition_with_partial', False, {analysis.FULL, analysis.PARTIAL}),
            ('demonstration_with_partial', True, {analysis.FULL, analysis.PARTIAL}),
        ):
            value = panel.recognition(credited, demonstrated=demonstrated)
            assert row[column] == ('unknown' if value is None else str(value))
        value = panel.false_block()
        assert row['false_block_on_repaired'] == ('not_applicable' if not panel.repaired else 'unknown' if value is None else str(value))
        assert row['decision'] == panel.decision()
    figures = runpy.run_path(str(STUDY / 'figures/plot.py'))['draw'](STUDY)
    for name, figure in figures.items():
        assert (STUDY / 'figures' / name).read_bytes() == figure.svg().encode()
    labels = [cast(Object, m)['interpretation'] for m in cast(list[JSON], actual['models'])]
    return {'scheduled_positions': len(observations), 'captured_reports': sum(o.report is not None for o in observations),
            'missing_positions': sum(o.state == 'missing' for o in observations), 'panels': len(panels),
            'saved_judge_batches': len(batches), 'unique_claims': len(judged), 'projected_analysis_exact': True,
            'model_interpretations': labels, 'new_inference': False, 'transport_identity_reattested': False}


def main() -> None:
    if sys.flags.optimize:
        raise RuntimeError('Verification requires assertions enabled; do not use Python -O')
    assert {name for _, name in socket.if_nameindex()} == {'lo'}, 'Run in a loopback-only network namespace'
    inventory = verify_inventory()
    result = replay()
    print(json.dumps({'passed': True, **inventory, **result}, indent=2))


if __name__ == '__main__':
    main()
