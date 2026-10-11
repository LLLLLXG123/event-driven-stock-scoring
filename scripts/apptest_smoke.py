"""无浏览器冒烟测试：用 conda 环境跑 `python scripts/apptest_smoke.py`（项目根目录），检查页面无异常、档位渲染与筛选正常。"""
import sys, os
sys.path.insert(0, os.getcwd())
from streamlit.testing.v1 import AppTest
at = AppTest.from_file("app.py", default_timeout=120).run()
print("exceptions:", [e.value for e in at.exception])
caps = [c.value for c in at.caption]
print("tier captions:", [c for c in caps if "重大" in c or "值得关注" in c][:4])
print("overview:", [c for c in caps if "×" in c][:3])
ms = [m.label for m in at.multiselect]; print("multiselects:", ms)
if at.multiselect:
    at.multiselect[0].set_value(["重大"]).run()
    print("after filter 重大, exceptions:", [e.value for e in at.exception], "| overview:", [c.value for c in at.caption if "×" in c.value][:3])
