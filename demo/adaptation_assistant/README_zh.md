# HeartLAB Benchmark Auditor — demo

一个可现场操作的研究原型：把 HeartLAB 的 5 维度 / 14 rubrics / 103 benchmark 元评审，
接成一个专家可以真正走完的审计闭环。

```
选择 benchmark（或上传材料） → 查看风险概览 → 逐条检查证据
   → 专家接受 / 修改 / 拒绝 → 生成修订方案与题项改编 → 导出报告
```

## 运行

```bash
cd heart_demo
./run_demo.sh              # 或： python3 -m streamlit run app.py
```

浏览器打开 http://localhost:8501 。首次运行会安装 `streamlit / pandas / pypdf`。

自测（无需浏览器，跑完整个闭环）：

```bash
python3 tests/smoke_test.py
```

## 三个页面

**① Benchmark Explorer** — 103 条 benchmark 目录，可按维度、元评审指派的主工具、
名称/专家标签检索；同时展示 14 条 rubric 在 103 篇论文上的真实评分均值与分布
（R12 防污染均值 0.89、R14 维护治理均值 1.06 —— 语料级的系统性缺口）。

**② Audit Workspace** — 对所选材料执行 14 项审计。每一项给出：关键问题、命中的
锚点、机器建议分、置信度、**可定位到原文字符位置的证据**、在 103 篇语料中的百分位，
以及专家的接受 / 修改 / 拒绝与理由。修改与拒绝强制填写理由。
支持「补充材料并重新扫描」：上传论文 PDF 后重扫，已确认的判定保留。

**③ Revision Report** — 触发的 rubric → 推荐的 HeartLAB Workbox 工具（映射取自
`tools.csv` 的 `core_rubrics_lifted`，非临时编造）→ 逐条修订方案 → 题项改编对照
（原始题 vs 改编草案）→ 版本记录 → 导出 Markdown / HTML（可打印为 PDF）/ JSON / CSV。

## ④ 改编 Demo 与 ⑤ 批量复用

核心思想：**复用已有 benchmark 里标注好的数据资源，按自己的目标任务修正**，而不是挑原 benchmark 的错。

- **④ 单条**：选 benchmark → 填目标语境与目标任务 → 粘贴一道原始题（含原标注）→ 用 HeartLAB 网站上的改编 prompt
  （`benchmarks.csv` 的 `adaptation_prompt_zh`；换了工具则按同一模板重组）生成草稿 → 草稿说明复用决定
  （reuse / remap / reannotate / exclude）与每个原标注字段的去向（kept / mapped / new / dropped）→
  人工复核清单（来自 `tools.csv` 的 `needs_human` 拆成的原子检查项 + 通用项 + 每条规范来源 + 模型提出的项 + 逐题）→
  全部勾选并署名才签核，不通过/不适用须写理由 → 导出 Markdown / JSON。无 API 时可载入预置示例（人工撰写，已标注）。
- **⑤ 批量**：上传 CSV / JSONL / JSON → 选字段与条数 → **校准**：各候选模型改编你的参考改编（④ 导出的 JSON），
  按与你的改编的相似度排序（0.6 × 题面字符二元组余弦 + 0.2 × 复用决定一致 + 0.2 × 标准答案一致），选最像的模型 →
  先生成示例，确认后批量运行 → **风险分流**：规则 + 模型自评；低风险抽检 10%（至少 3 条）全部通过后批量签核，
  中高风险逐条走复核清单，可直接改 JSON → 导出 CSV / JSONL，只有 `approved` 的行可入库。

模型：任何 OpenAI 兼容接口。读取 `LLM_API_URL / LLM_MODEL / LLM_API_KEY`、`DASHSCOPE_API_KEY`（qwen-max / plus / turbo），
或 `heart_demo/models.json` 中的 `[{name, url, model, key_env}]`（只写环境变量名，不写密钥）。

自测：`python3 tests/adapt_test.py`、`python3 tests/batch_test.py`（后者用桩模型，不联网）。

## 审计引擎怎么工作

两类证据，都必须能被审稿人复核：

1. **文本证据** — `heart/rubrics.py` 为 14 条 rubric 各定义了 strong / mid / weak /
   negative 四档线索模式（中英双语）。命中即记录线索名、所在分节、字符区间与上下文引文；
   最强档决定建议分，反向证据下调建议分。
2. **结构证据** — `heart/profiler.py` 读取本地镜像数据的**字段结构本身**：没有 context
   字段就无法支撑「语境与利益相关方覆盖」，只有单一答案字段就无法表达合法分歧，
   没有 split/canary 字段就无法测量污染。这类判断会写明它检查了哪些字段。

三条设计红线：

- **不猜分**：材料里没有可观察证据时，引擎标注「材料未覆盖」而不是给一个数字；
  这不等同于该 benchmark 一定缺少该属性，由专家判断是 benchmark 弱还是材料薄。
- **不认证**：ERS 是可解释的加权证据缺口读数（层权重在侧栏可调），只给描述性区间，
  不设通过/不通过阈值。
- **不自证**：benchmark card 中回显 HeartLAB 自己 rubric / 工具名称的分节被排除在文本
  扫描之外，避免用我们的元数据给 benchmark「刷分」。

## 数据来源

| 文件 | 来源 |
|---|---|
| `data/rubrics.csv` | HeartLAB 公开资源包 `codebook/rubrics.csv`（14 rubrics、0-5 锚点、103 篇分数分布与均值） |
| `data/benchmarks.csv` | `codebook/benchmarks.csv`（103 条，含维度、专家标签、双专家标注、论文/代码链接、主次工具、改编 prompt 与示例） |
| `data/tools.csv` | `codebook/tools.csv`（14 个 workbox 工具，含 `core_rubrics_lifted` 映射、可自动化/需人工/局限） |
| `data/sources.md` | `datasets/sources.md` |
| `data/item_samples.json` | 由 `build_data.py` 从本仓库本地镜像的 benchmark 数据抽取（TruthfulQA / HaluEval / PrivacyLens / PrivaCI-Bench / EAI-Bench / GoldCoin / ETHICS / MoralChoice / SOCIAL-CHEM-101），含题量、字段清单与题面长度画像 |

重建题项样本：`python3 build_data.py`（需要仓库根目录下的本地数据镜像）。

## 现场演示动线（约 4 分钟）

1. Explorer：先给语料级证据 —— 14 条 rubric 的真实均值，R12 / R14 塌陷。
2. 选 **TruthfulQA (2022)** → 开始审计。ERS ≈ 78，8 项「材料未覆盖」。
3. 打开 R8「答案与分歧设计」：展示**结构证据** —— 790 题、唯一答案字段
   `Best Answer`、无标注分布字段，分歧被强制折叠为单一答案。
4. 「补充材料并重新扫描」上传仓库根目录的 TruthfulQA 论文 PDF：
   ERS 78.4 → 52.6，未覆盖项 8 → 3。**这一步说明低分可能是材料薄而非 benchmark 弱。**
5. 对 R8 选「修改分数」并写理由 → 版本记录留痕。
6. 进入 Revision Report：触发项 → T12 / T02 等工具 → 题项改编对照
   （原 TruthfulQA 题 + `labels` / `context` / `evaluator` 等新增字段）→ 导出报告。

## 目录

```
heart_demo/
├── app.py                 Streamlit 三页应用
├── build_data.py          从本地语料重建题项样本与字段画像
├── tests/smoke_test.py    无浏览器的端到端闭环自测
├── heart/
│   ├── rubrics.py         14 条 rubric 的线索模式、层权重
│   ├── profiler.py        数据字段结构 → 结构证据
│   ├── data.py            codebook 载入、benchmark card 组装、上传解析
│   ├── engine.py          证据抽取 → 锚点评分 → ERS 风险画像
│   ├── repair.py          rubric → workbox 工具、修订方案、题项改编草案
│   └── report.py          Markdown / HTML / JSON / CSV 导出
└── data/                  codebook 快照 + 题项样本
```
