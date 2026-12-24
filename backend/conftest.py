"""阻止 pytest 收集 backend/ 根目录下的手工验证脚本。

test_*.py 在模块顶部调用 tempfile.mkdtemp() 做隔离（导入即执行），
清理只写在 __main__ 分支；被 pytest import 时会留下空临时目录。
pytest 套件统一在 backend/tests/ 下运行。
"""
collect_ignore_glob = ["test_*.py"]
