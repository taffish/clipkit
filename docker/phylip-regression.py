"""Verify 2.16.2 PHYLIP adapters with synthetic inputs and exact roundtrips."""
import io
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

from Bio import AlignIO
from clipkit.files import _read_alignment, get_alignment_and_format
from clipkit.formats import FileFormat

fixtures = {
    'phylip_relaxed': (
        ' 2 12\nshort_taxon  ACGTACGTACGT\nmuch_longer_taxon_name  ACGTTAGTACGA\n',
        ['short_taxon', 'much_longer_taxon_name']),
    'phylip_sequential': (
        ' 2 12\ntaxon_one ACGTAC\nGTACGT\ntaxon_two ACGTTA\nGTACGA\n',
        ['taxon_one', 'taxon_two']),
}
expected_sequences = ['ACGTACGTACGT', 'ACGTTAGTACGA']
cases = []
with tempfile.TemporaryDirectory(prefix='clipkit-phylip-', dir=os.environ.get('TMPDIR', '/tmp')) as temp:
    root = Path(temp)
    for fmt, (text, names) in fixtures.items():
        source = root / (fmt + '.phy')
        source.write_text(text)
        kind = FileFormat(fmt)
        assert kind.biopython_name == fmt.replace('_', '-')
        for declared in (None, fmt):
            alignment, detected = get_alignment_and_format(str(source), declared)
            assert detected == kind
            assert [r.id for r in alignment] == names
            assert [str(r.seq) for r in alignment] == expected_sequences
            cases.append(fmt + (':auto-read' if declared is None else ':explicit-read'))
        for stream in (io.StringIO(text), io.BytesIO(text.encode('ascii'))):
            alignment = _read_alignment(stream, kind)
            assert [r.id for r in alignment] == names
            assert [str(r.seq) for r in alignment] == expected_sequences
            assert not stream.closed
            cases.append(fmt + ':' + type(stream).__name__)
        for declared in (None, fmt):
            destination = root / (fmt + ('-auto.phy' if declared is None else '-explicit.phy'))
            report = destination.with_suffix('.json')
            argv = [sys.executable, '-m', 'clipkit', str(source), '-m', 'gappy', '-g', '0.9',
                    '-s', 'nt', '-o', str(destination), '-of', fmt, '--report_json', str(report), '-q']
            if declared is not None:
                argv += ['-if', declared]
            result = subprocess.run(argv, capture_output=True, timeout=30)
            assert result.returncode == 0, (argv, result.stdout, result.stderr)
            output = AlignIO.read(destination, kind.biopython_name)
            assert [r.id for r in output] == names
            assert [str(r.seq) for r in output] == expected_sequences
            data = json.loads(report.read_text())
            assert data['status'] == 'completed' and data['stats']['output_length'] == 12
            assert data['input_file_format'] == data['output_file_format'] == fmt
            assert source.read_text() == text
            cases.append(fmt + (':auto-CLI-roundtrip' if declared is None else ':explicit-CLI-roundtrip'))
print('PHYLIP_OK', json.dumps(cases))
