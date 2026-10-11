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

# 点开一条事件，检查详情里的新颖度行（首发/跟进）
import time
# 先勾"仅看已解析"，只点开已有解析的事件——否则点开会触发真实的 DeepSeek 按需解析（产生费用）
at = AppTest.from_file("app.py", default_timeout=120).run()
at.checkbox[0].check().run()
ev_btn = next(b for b in at.button if str(b.key or "").startswith("ev_"))
t0 = time.time()
ev_btn.click().run()
print("expand exceptions:", [e.value for e in at.exception], f"| 用时 {time.time() - t0:.1f}s")
print("novelty caption:", [c.value for c in at.caption if c.value.startswith("新颖度")])
