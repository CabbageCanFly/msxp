"""Production imports must work without the repository's developer tools."""
import ast
from pathlib import Path
import subprocess
import sys

ROOT=Path(__file__).resolve().parents[1]


def test_runtime_has_no_developer_tool_imports():
    tools={path.stem for path in (ROOT/'tools').glob('*.py')}
    for path in (ROOT/'src/exp_tracker').rglob('*.py'):
        for node in ast.walk(ast.parse(path.read_text(encoding='utf-8'))):
            modules=([node.module] if isinstance(node,ast.ImportFrom) and not node.level else
                     [alias.name for alias in node.names] if isinstance(node,ast.Import) else [])
            assert not any(module and module.split('.')[0] in tools|{'tools'} for module in modules),path.name


def test_capture_imports_without_tools_or_an_installed_checkout(tmp_path):
    code="import sys;sys.path.insert(0,sys.argv[1]);from exp_tracker.runtime import coordinator,capture;from exp_tracker.ocr import hud_layout;from exp_tracker.identity import capture_identity;assert not any(p.endswith('/tools') or p.endswith('\\tools') for p in sys.path);print(coordinator.__file__)"
    result=subprocess.run([sys.executable,'-I','-c',code,str(ROOT/'src')],cwd=tmp_path,
                          capture_output=True,text=True,check=True)
    assert str(ROOT/'src/exp_tracker/runtime/coordinator.py') in result.stdout
