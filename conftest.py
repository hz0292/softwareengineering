"""pytest 配置：让仓库根目录进入模块搜索路径。

CI 分支 ``ci-tests`` 把测试放在仓库根目录的 ``tests/`` 下，测试代码直接
``import backend``、``import shared``、``import frontend``，因此这里只需要把
仓库根目录加入 ``sys.path``，不依赖任何外部程序目录。
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
