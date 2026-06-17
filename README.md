# html_generator

这个目录里有一个小工具，用来给“原文/译文成对”的 HTML 加上 **点击高亮对应句子/段落** 的交互。

你现有的 HTML 约定是：
- 同一个 `et-pair-xxx` 表示一对翻译
- `et-src` 表示原文块
- `et-tr` 表示译文块

## 用法

### 0) 你只想 `python main.py`

`main.py` 里已经在写文件前调用了 `inject_et_pair_highlight(...)`，所以：

另外，`main.py` 生成的 HTML 现在会**同时保留顶部目录**，并新增一个**可左右停靠、可收起的侧边目录**（默认左侧）：
- 目录条目过多：侧边目录区域可纵向滚动
- 条目文字过长：侧边目录里会省略显示，鼠标悬浮可用 tooltip 查看完整标题
- 目录宽度可调：鼠标拖动侧边目录靠页面的一条竖边即可调整宽度
- 阅读时会自动高亮“当前阅读位置”对应的目录条目（背景色）
- 从章节回目录：点击章节开头的 `↩` 会跳转到**顶部目录**；侧边目录会根据滚动位置/URL hash 同步高亮对应条目

侧边目录按钮：
- `收起/目录`：展开/收起侧边目录
- `右侧/左侧`：切换目录停靠在页面左侧/右侧
- `禁用/启用`：开启/关闭“原文/译文成对”的点击高亮（默认关闭）

侧边目录相关的用户偏好会保存到 `localStorage`，刷新页面也不会丢失：
- 目录宽度
- 停靠在左侧/右侧
- 收起/展开状态
- 是否启用原文/译文高亮

实现位置（方便你自己改样式/交互）：
- CSS：`assets/et_toc_sidebar.css`
- JS：`assets/et_toc_sidebar.js`
`main.py` 会在生成 HTML 时读取这两个文件，并把内容内嵌进输出（所以生成的 HTML 仍然是单文件、可直接分享）。

点击高亮（`et_pair_highlight.py`）的实现位置：
- CSS：`assets/et_pair_highlight.css`
- JS：`assets/et_pair_highlight.js`
`et_pair_highlight.py` 会在注入时读取这两个文件，并把内容内嵌进输出。

- 只要你是通过 `main.py` 生成 `output.html` 的：直接运行 `python .\main.py`，生成出来的 HTML 打开就自带点击高亮效果
- `et_pair_highlight.py` 主要用于：你手头已经有现成 `.html`（不想重新从 epub 生成），想“补打补丁”注入脚本

如果你希望 **句子级高亮尽量做到语义对应（而不是按句子序号粗略对应）**，需要额外安装依赖并启用“语义对齐”（见下文）。

### 1) 给单个 HTML 注入脚本（推荐）

```powershell
cd d:\sourcecode\html_generator

# 不改原文件，生成 output.pair.html
python .\et_pair_highlight.py --no-in-place .\output.html

# 或：直接原地修改（默认会生成 .bak 备份）
python .\et_pair_highlight.py --in-place .\output.html
```

如果你的 HTML 还是“原文一段 + 紧跟一段中文译文（`lang="zh"`）”这种**原始导出格式**（还没有 `et-src/et-tr/et-pair-xxx` 标记），可以用 `--auto-tag-zh` 自动补齐标记：

```powershell
cd d:\sourcecode\html_generator

# 生成 The Great Mental Models.pair.html（保留原始列表/脚注结构，不会把 <ol> 拆开或打平）
python .\et_pair_highlight.py --no-in-place --auto-tag-zh ".\The Great Mental Models.html"
```

`--auto-tag-zh` 的策略是：只对 **相邻的** 块级文本标签（`p/h1~h6`）做配对标记，避免把 `<ol>/<ul>/<li>` 这类容器当成“一对段落”去处理，从而导致“译文跑到所有原文后面/列表译文变成纯文本”的问题。

生成/修改后的 HTML 用浏览器打开即可。

### 2) 批量处理目录下所有 .html

```powershell
python .\et_pair_highlight.py --in-place .\
```

## 交互规则

- 点击句子：高亮这一对“句子”
- 点击页面空白处（非原文/译文区域）：取消高亮

句子级高亮的实现方式是：注入的 JS 会在点击时对当前块的 `textContent` 做分句，并用 `Range.getClientRects()` 计算句子对应的屏幕矩形，然后在页面上叠加一层高亮矩形（`pointer-events: none`）。

这个方案的特点是 **完全不改写原始 HTML 结构**：
- 原有的 `<ol>/<li>` 列表结构、换行排版不会被打平
- 原有的 `<a>`、脚注上标/下标（通常是 `<a><sup>...</sup></a>`）、`<i>/<em>` 等行内标签仍可正常点击/跳转

### 对齐不是 1:1 时怎么办？

这里有两种策略：

- **默认（无依赖）**：按相对位置做近似映射（比如点原文第 3/10 句，会去高亮译文大约第 3/8 句）
- **语义对齐（推荐）**：用多语种句向量模型对每个 `.et-src/.et-tr` 配对块内的句子做对齐（支持 1↔N 合并/拆分），把对齐结果写到配对块元素的 `data-et-map`（并记录 `data-et-sent-count`）；点击句子时优先按这个映射高亮

语义对齐不是数学意义上的“100% 保证”，但在正常“忠实翻译”的文本里，准确率会显著高于按序号映射；要做到真正 100%，需要翻译流程本身按句子粒度产出并保留 ID（或人工校正）。

## 安装与语义对齐

语义对齐逻辑在 `et_sentence_align.py`，`main.py` 会在生成 HTML 时自动尝试调用它：
- 如果检测到页面里有 `.et-src/.et-tr`，并且你安装了 `sentence-transformers`，就会为每对配对块计算句子对齐，并写入 `data-et-map` / `data-et-sent-count`（以及 `data-et-uid`）
- 如果没装依赖或对齐过程中出错，会打印 `Sentence alignment skipped: ...`，页面端会回退到“按相对位置”的句子对应

补充说明：
- `et_sentence_align.py` 本身是 **非破坏性** 的：它不会改写/打平 HTML；它只会在 `.et-src/.et-tr` 元素上写入 `data-et-uid`、`data-et-map`、`data-et-sent-count`。
- 句子高亮本身也不改写 DOM：由注入的 JS 在点击时计算句子范围并用覆盖层高亮。

默认会生成 **一句原文 → 一句译文** 的映射（每个句子只会高亮对侧一个句子）。如果你希望允许 1↔N/ N↔1（点击一句高亮多句），可以设置环境变量把 `max_group` 调大：

```powershell
$env:ET_SENTENCE_ALIGN_MAX_GROUP = "3"
python .\main.py
```

### 对齐进度条

对齐过程会在终端输出一个进度条（按段落对计数）。如果你不想显示，可以关闭：

```powershell
$env:ET_SENTENCE_ALIGN_PROGRESS = "0"
python .\main.py
```

### 性能：批量编码（推荐）

对齐的主要耗时通常在 `SentenceTransformer.encode(...)`。如果你对每个段落都单独调用一次 encode，会非常慢。

本项目的实现会把多个段落的句子 **按块（chunk）批量编码**，这比“对段落开多进程并行”更稳、更省内存，也更符合 PyTorch 的吞吐方式。

你可以用环境变量调参（吞吐 vs 内存）：

```powershell
# 每次 encode 的 batch size（越大越快，但占用更多内存/显存）
$env:ET_SENTENCE_ALIGN_ENCODE_BATCH_SIZE = "64"

# 每个 chunk 最多累计多少句子后就触发一次 encode（越大 encode 调用次数越少，但会占用更多内存）
$env:ET_SENTENCE_ALIGN_CHUNK_MAX_SENTENCES = "2048"

python .\main.py
```

安装依赖：

```powershell
cd d:\sourcecode\html_generator
python -m pip install -r .\requirements.txt
```

### 模型大小 / 默认下载位置

以默认模型 `sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2` 为例：
- 权重文件（`model.safetensors` 或 `pytorch_model.bin`）约 **471 MB**
- 加上 tokenizer / 配置等，实际需要的下载量大约 **~0.5 GB**

注意：这个仓库在 Hugging Face 上显示总大小约 4.6 GB，是因为还包含 ONNX/OpenVINO 等导出文件；正常用 `SentenceTransformer(...)` 只会拉取运行所需的文件，不会把这些全部下下来。

默认缓存位置由 Hugging Face Hub 决定，通常在（Windows）：
- `C:\Users\<你>\.cache\huggingface\hub`

你也可以运行下面这句打印真实缓存目录（需要安装依赖后）：

```powershell
python -c "from huggingface_hub.constants import HF_HUB_CACHE; print(HF_HUB_CACHE)"
```

### 预下载 + 指定本地加载路径（仍然只跑 `python main.py`）

1) 先把模型下载到本地目录（推荐用 Hugging Face CLI，并排除 onnx/openvino）：

```powershell
python -m pip install -U huggingface_hub
huggingface-cli download sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2 --local-dir D:\models\paraphrase-multilingual-MiniLM-L12-v2 --exclude "onnx/*" "openvino/*"
```

2) 设置环境变量，让 `main.py` 从本地目录加载（不再联网下载）：

```powershell
$env:ET_SENTENCE_ALIGN_MODEL = "D:\models\paraphrase-multilingual-MiniLM-L12-v2"
python .\main.py
```

### 指定下载缓存目录（可选）

如果你只是想把下载缓存放到某个盘（例如 D 盘），可以在运行前设置：

```powershell
$env:HF_HOME = "D:\hf"
python .\main.py
```

## 注意事项

- 高亮是覆盖层实现，不会改变 DOM；窗口缩放/字体变化会导致矩形位置过期，脚本会在 `resize` 时自动清除高亮。
 - 如果你想禁用句子级高亮，可以在 HTML 的 `<body>` 上加：

```html
<body data-et-sentence-level="0">
```

这样就会禁用运行时切句。

- 手机上打开后“正文很窄/空白很多”：这是侧边目录在桌面模式下通过修改 `body` 的 `margin-left/right` 为目录预留空间导致的（桌面端 OK，但手机端会显得比例很怪）。
  - 现已在 `assets/et_toc_sidebar.js` 做窄屏适配：`<= 768px` 默认收起，并且不再挤压正文（目录展开时覆盖显示）。
  - 旧的已导出 HTML 需要重新生成一次，才能带上更新后的内嵌脚本。

- 手机上打开 HTML 中文乱码（例如显示成“å…¨éƒ¨ …”）：通常是因为文件开头没有**尽早**声明编码，手机端 WebView 会用错误的默认编码去猜。
	- 确保输出是 UTF-8，并且在文件前 ~1KB 内有：`<meta charset="utf-8">`（要放在大段 `<style>` 之前）。
	- `main.py` 已修复为输出完整 HTML，并在最前面写入 UTF-8 charset。
	- 对于已经生成好的旧 `.html`，可以直接“补丁式”修复：

```powershell
cd d:\sourcecode\html_generator

# 先检查哪些文件缺少 early charset
python .\et_fix_charset.py .\output.html

# 修复（原地修改，默认会生成 .bak）
python .\et_fix_charset.py --fix --in-place .\output.html
```
