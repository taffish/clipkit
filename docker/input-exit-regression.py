"""Check upstream 2.17 failure statuses, no new artifacts, recovery and repeat."""
import os
import subprocess
import sys
import tempfile
from pathlib import Path

with tempfile.TemporaryDirectory(prefix='clipkit-input-', dir=os.environ.get('TMPDIR', '/tmp')) as tmp:
    root = Path(tmp)
    good = root / 'input.fa'
    source = b'>one\nACGT\n>two\nACG-\n'
    good.write_bytes(source)
    bad = root / 'bad.fa'
    bad.write_text('>one\nACGT\n>two\nACG\n')
    cases = [
        ('missing', ['absent.fa'], 1, b'Input file does not exist'),
        ('directory', ['.'], 1, b'Input file does not exist'),
        ('bad', ['bad.fa'], 1, b'Format type could not be read'),
        ('bad-validate', ['bad.fa', '--validate_only'], 1, b'Format type could not be read'),
        ('bad-with-log', ['bad.fa', '-l'], 1, b'Format type could not be read'),
        ('threads', ['input.fa', '--threads', '0'], 2, b'Threads must be'),
        ('c3-codon', ['input.fa', '-m', 'c3', '-co'], 2, b'incompatible'),
        ('cst-no-aux', ['input.fa', '-m', 'cst'], 2, b'CST mode requires'),
        ('cst-missing-aux', ['input.fa', '-m', 'cst', '-a', 'absent.sites'], 1, b'Auxiliary file does not exist'),
        ('unknown-option', ['input.fa', '--invalid-taf-option'], 2, b'unrecognized arguments'),
    ]
    for name, args, status, diagnostic in cases:
        out = root / (name + '.out.fa')
        proc = subprocess.run([sys.executable, '-m', 'clipkit', *args, '-o', str(out)], cwd=root, capture_output=True)
        assert proc.returncode == status and diagnostic in proc.stdout + proc.stderr, (name, proc.returncode, proc.stdout, proc.stderr)
        assert not out.exists() and not out.with_name(out.name + '.log').exists(), name
        assert good.read_bytes() == source
    same = subprocess.run([sys.executable, '-m', 'clipkit', 'input.fa', '-o', 'input.fa'], cwd=root, capture_output=True)
    assert same.returncode == 2 and b"same name" in same.stdout + same.stderr
    assert good.read_bytes() == source
    denied = root / 'denied.fa'
    denied.write_bytes(source)
    denied.chmod(0)
    if os.getuid() != 0:
        proc = subprocess.run([sys.executable, '-m', 'clipkit', str(denied), '-o', 'denied.out.fa'], cwd=root, capture_output=True)
        assert proc.returncode == 1 and not (root / 'denied.out.fa').exists(), (proc.returncode, proc.stderr)
    denied.chmod(0o600)
    bad.write_bytes(source)
    out = root / 'recovered.fa'
    args = [sys.executable, '-m', 'clipkit', str(bad), '-m', 'gappy', '-g', '0.5', '-o', str(out), '-l']
    subprocess.run(args, cwd=root, check=True, capture_output=True)
    first = out.read_bytes()
    assert first == b'>one\nACG\n>two\nACG\n'
    subprocess.run(args, cwd=root, check=True, capture_output=True)
    assert out.read_bytes() == first and bad.read_bytes() == source and good.read_bytes() == source
    print('INPUT_EXIT_OK: input=1; usage=2; same-path-preserved; fresh-log-cleanup; recovery-repeat')
