"""单元测试包（位于仓库根目录的 tests/ 下）。

CI 分支 ``ci-tests`` 直接运行仓库内的测试，程序代码就在仓库根目录，
因此这里把仓库根目录加入模块搜索路径即可。
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
