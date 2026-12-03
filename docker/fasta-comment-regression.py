"""Check leading FASTA comments without changing the upstream parser."""
import io
import json
import os
import subprocess
import sys
import tempfile
import threading
from pathlib import Path

import clipkit.files as files
from clipkit.formats import FileFormat

PLAIN = '>one first\nAC-GTA\n>two second\nACTGTA\n'
COMMENT = ';~schema: https://example.invalid/synthetic\n;metadata\n'
EXPECTED = [('one', 'one first', 'AC-GTA'), ('two', 'two second', 'ACTGTA')]
rows = []


def check(label, source, fmt):
    alignment, detected = files.get_alignment_and_format(source, fmt)
    assert detected == FileFormat.fasta, label
    assert [(r.id, r.description, str(r.seq)) for r in alignment] == EXPECTED, label
    rows.append(label)


with tempfile.TemporaryDirectory(prefix='clipkit-fasta-', dir=os.environ.get('TMPDIR', '/tmp')) as tmp:
    root = Path(tmp)
    threshold = files._FASTA_BLOCK_MIN_FILE_BYTES
    try:
        for fast in (False, True):
            files._FASTA_BLOCK_MIN_FILE_BYTES = 1 if fast else threshold
            for index, prefix in enumerate((COMMENT, '\n\n' + COMMENT + '\n', ';\n', '\n')):
                for newline in ('\n', '\r\n', '\r'):
                    f = root / 'commented.fa'
                    f.write_bytes((prefix + PLAIN).replace('\n', newline).encode())
                    for fmt in (None, FileFormat.fasta):
                        check(f'file:{fast}:{index}:{newline!r}:{fmt}', str(f), fmt)
        for stream in (io.StringIO, io.BytesIO):
            for newline in ('\n', '\r\n', '\r'):
                text = (COMMENT + PLAIN).replace('\n', newline)
                data = text.encode() if stream is io.BytesIO else text
                handle = io.StringIO(data, newline=None) if stream is io.StringIO else stream(data)
                check(f'stream:{stream.__name__}:{newline!r}', handle, FileFormat.fasta)
    finally:
        files._FASTA_BLOCK_MIN_FILE_BYTES = threshold

    fifo = root / 'input.fifo'
    os.mkfifo(fifo)
    failures = []

    def write_fifo():
        try:
            with fifo.open('w') as handle:
                handle.write(COMMENT + PLAIN)
        except Exception as exc:
            failures.append(repr(exc))

    writer = threading.Thread(target=write_fifo, daemon=True)
    writer.start()
    check('fifo:explicit-fasta', str(fifo), FileFormat.fasta)
    writer.join(5)
    assert not writer.is_alive() and not failures, failures

    for index, invalid in enumerate((COMMENT, COMMENT + 'not-a-header\nACGT\n',
                                      '>one\nACGT\n;internal\n>two\nACGT\n')):
        f = root / 'invalid.fa'
        f.write_text(invalid)
        try:
            files.get_alignment_and_format(str(f), FileFormat.fasta)
        except ValueError:
            rows.append(f'invalid:{index}:rejected')
        else:
            raise AssertionError(f'Invalid FASTA accepted: {index}')

    results = []
    for name, raw in (('plain', PLAIN), ('commented', COMMENT + PLAIN)):
        f = root / (name + '.fa')
        f.write_text(raw)
        output = root / (name + '.trimmed.fa')
        report = root / (name + '.json')
        args = [sys.executable, '-m', 'clipkit', str(f), '-m', 'gappy', '-g', '0.5',
                '-o', str(output), '-of', 'fasta', '--report_json', str(report), '-q']
        run = subprocess.run(args, capture_output=True, timeout=45)
        assert run.returncode == 0 and output.is_file() and report.is_file(), (name, run.stderr)
        results.append((output.read_bytes(), json.loads(report.read_text())['stats']))
        assert f.read_text() == raw
    assert results[0] == results[1], 'Leading metadata changed trimming or statistics'
    rows.append('cli:commented-equals-plain')

print('FASTA_COMMENTS_OK', json.dumps({'cases': rows, 'count': len(rows)}))
