# securities — 事件驱动股票影响分析工具

本地运行的网页工具：抓财经新闻 → 打分排序 → DeepSeek 深度解析 → 网页展示。

## 快速开始
1. `pip install -r requirements.txt`
2. 复制 `.env.example` 为 `.env`，填入 DeepSeek API key
3. 跑流水线抓取+解析：`python -m securities.pipeline`
4. 启动网页：`streamlit run app.py`

详见 `docs/`。
