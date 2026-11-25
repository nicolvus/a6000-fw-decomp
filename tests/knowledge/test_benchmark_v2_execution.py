"""A failed search must not be scored as a correct abstention."""
import importlib.util
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

SCRIPTS = Path(__file__).resolve().parents[2] / 'scripts/knowledge'
sys.path.insert(0, str(SCRIPTS))
spec = importlib.util.spec_from_file_location('benchmark_v2', SCRIPTS / 'benchmark_v2.py')
assert spec is not None and spec.loader is not None
benchmark = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = benchmark
spec.loader.exec_module(benchmark)


class ExecutionTest(unittest.TestCase):
    def test_failed_search_is_not_a_successful_negative(self):
        item = {'id': 'missing', 'category': 'negative', 'subsystem': 'test', 'note': ''}
        commands = {'ask': [sys.executable, '-c', 'import sys; sys.exit(2)']}
        with patch.object(benchmark, 'methods_for', return_value=commands):
            result = benchmark.bench_one(item)[0]
        self.assertFalse(result.hit)
        self.assertFalse(result.execution_ok)
        self.assertEqual(result.exit_code, 2)

    def test_rg_exit_one_is_a_valid_no_match(self):
        item = {'id': 'missing', 'category': 'negative', 'subsystem': 'test', 'note': ''}
        commands = {'rg': [sys.executable, '-c', 'import sys; sys.exit(1)']}
        with patch.object(benchmark, 'methods_for', return_value=commands):
            result = benchmark.bench_one(item)[0]
        self.assertTrue(result.hit)
        self.assertTrue(result.execution_ok)
        self.assertEqual(result.exit_code, 1)

    def test_missing_executable_is_an_execution_error(self):
        item = {'id': 'missing', 'category': 'negative', 'subsystem': 'test', 'note': ''}
        with patch.object(benchmark, 'methods_for', return_value={'ask': ['/nonexistent/a6000-tool']}):
            result = benchmark.bench_one(item)[0]
        self.assertFalse(result.hit)
        self.assertFalse(result.execution_ok)
        self.assertEqual(result.exit_code, 127)

    def test_report_records_errors_instead_of_negative_hits(self):
        item = {'id': 'missing', 'category': 'negative', 'subsystem': 'test', 'note': ''}
        commands = {'ask': [sys.executable, '-c', 'import sys; sys.exit(2)']}
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            reference, report = root / 'reference.json', root / 'report.md'
            reference.write_text(json.dumps([item]))
            with patch.object(benchmark, 'methods_for', return_value=commands), \
                 patch.object(sys, 'argv', ['benchmark_v2.py', '--reference', str(reference), '--out', str(report)]):
                benchmark.main()
            self.assertIn('| negative | ask | missing | ERROR |', report.read_text())
            self.assertIn('no demuestra respaldo semántico', report.read_text())
            self.assertNotIn('Precision@1', report.read_text())
            self.assertFalse(json.loads(report.with_suffix('.json').read_text())[0]['execution_ok'])

    def test_large_output_is_marked_incomplete(self):
        item = {'id': 'large', 'category': 'negative', 'subsystem': 'test', 'note': ''}
        commands = {'rg': [sys.executable, '-c', 'print("x" * 1200000)']}
        with patch.object(benchmark, 'methods_for', return_value=commands):
            result = benchmark.bench_one(item)[0]
        self.assertFalse(result.execution_ok)
        self.assertFalse(result.hit)
        self.assertEqual(result.exit_code, 125)
        self.assertLessEqual(result.bytes_, 1048576)

    def test_timeout_is_marked_incomplete(self):
        item = {'id': 'slow', 'category': 'negative', 'subsystem': 'test', 'note': ''}
        commands = {'ask': [sys.executable, '-c', 'import time; time.sleep(2)']}
        with patch.object(benchmark, 'methods_for', return_value=commands), patch.object(benchmark, 'TIMEOUT_SECONDS', 0.05):
            result = benchmark.bench_one(item)[0]
        self.assertFalse(result.execution_ok)
        self.assertEqual(result.exit_code, 124)

    def test_negative_does_not_accept_abstention_with_fabricated_claim(self):
        item = {'category': 'negative', 'graph_start': 'fake-node'}
        self.assertFalse(benchmark.score(item, 'ask', 'Sin resultados. Sin embargo FUN_50004 existe.'))
        self.assertFalse(benchmark.score(item, 'graph', 'Sin relaciones; además FUN_50004 existe.'))

    def test_exact_abstention_messages_are_accepted(self):
        item = {'category': 'negative', 'graph_start': 'fake-node'}
        self.assertTrue(benchmark.score(item, 'ask', 'Sin resultados.\n'))
        text = ('Sin relaciones desde fake-node en esa dirección (0 saltos): el grafo actual '
                'no conecta este nodo con nada más, no es evidencia de que no exista relación.\n')
        self.assertTrue(benchmark.score(item, 'graph', text))

    def test_invalid_utf8_is_execution_error_not_evidence(self):
        item = {'id': 'invalid', 'category': 'negative', 'subsystem': 'test', 'note': ''}
        commands = {'ask': [sys.executable, '-c', 'import sys; sys.stdout.buffer.write(bytes([255]))']}
        with patch.object(benchmark, 'methods_for', return_value=commands):
            result = benchmark.bench_one(item)[0]
        self.assertFalse(result.execution_ok)
        self.assertFalse(result.hit)
        self.assertEqual(result.exit_code, 126)

    def test_router_abstention_with_metadata_is_valid_without_extra_claims(self):
        item = {'category': 'negative'}
        output = '[router] consulta clasificada como: identifier\nSin resultados.\n'
        self.assertTrue(benchmark.score(item, 'ask', output))
        self.assertFalse(benchmark.score(item, 'ask', output + 'FUN_50004 existe.\n'))
