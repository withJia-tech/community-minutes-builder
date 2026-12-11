"""The reconciliation evaluation meets its thresholds and its report is current."""
import subprocess
import sys

from helpers import REPO

TOOL = REPO / 'tools' / 'eval_reconcile.py'


def test_thresholds_met_and_report_up_to_date():
    result = subprocess.run([sys.executable, str(TOOL), '--check'],
                            capture_output=True, text=True, timeout=120)
    assert result.returncode == 0, result.stdout + result.stderr
    assert 'OK     thresholds met' in result.stdout


def test_report_states_its_limits():
    text = ' '.join((REPO / 'research' / 'reconcile-eval.md').read_text(encoding='utf-8').split())
    assert 'Every scenario is invented' in text
    assert 'do not measure real meetings' in text
