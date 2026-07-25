# docai-web2md

独立 Python 工具，用于将网页转换为 Markdown 格式，采用**优先级架构**。

> 📖 **文档导航**
> - **SKILL.md** - Claude Code 使用指南（如何调用此技能）
> - **README.md** - 本文档（工具功能说明和独立使用）
> - **tools/convert.py** - 实际转换代码实现
> - **共享参考**: [web-sources.md](../../shared/references/web-sources.md) - 平台支持矩阵

## 核心特性

- ✅ **Jina Reader API 优先** - 零安装，最快最简单（微信公众号除外）
- ✅ **Firecrawl API 支持** - 高级爬虫需求
- ✅ **Python 智能回退** - 以上方法失败时自动切换
- ✅ **arXiv HTML 优先** - 优先获取 HTML 版，失败时回退 PDF
- ✅ **X Article 正文图片** - 读取结构化 Article block，按原文顺序恢复正文插图
- ✅ **多平台支持** - 微信公众号（直接 Python）、静态博客、动态页面等

## 优先级策略

```python
# 转换流程
输入 URL
    ↓
是 arXiv? → 转换为 HTML URL
    ↓
是微信公众号? → 直接 Python 方法 ⭐
    ↓
是 X Article? → 读取结构化正文和内嵌图片
    ↓ (失败)
尝试 Jina Reader API (快速)
    ↓ (失败)
尝试 Firecrawl API (需要密钥)
    ↓ (失败)
Python 方法 (回退)
    ↓
arXiv? → 下载 PDF 提取
```

**微信公众号特殊处理**：由于 Jina Reader 对微信公众号支持不佳，直接使用 Python 方法以确保最佳效果。

## 快速开始

### 方式 1: 使用 uv（推荐）

```bash
# 1. 安装 uv（如果尚未安装）
curl -LsSf https://astral.sh/uv/install.sh | sh

# 2. 在 docai-skills 目录初始化环境
cd docai-skills
uv sync

# 3. 执行脚本（无需激活环境）
uv run python skills/docai-web2md/tools/convert.py https://www.breezedeus.com/article/ai-agent-context-engineering
```

### 方式 2: 直接使用 skill 入口（自动选择环境）

```bash
python3 skills/docai-web2md/tools/convert.py https://www.breezedeus.com/article/ai-agent-context-engineering
```

入口会在导入依赖前自动检查运行时，依次尝试当前解释器、项目内已有的
`.venv`/`venv`/`env`、uv 项目环境，以及 Poetry/Pipenv/pyenv 返回的解释器。
如果检测到 uv 和项目 `pyproject.toml`，会通过 `uv run --project ...` 创建或同步
隔离环境；不会默认修改系统 Python。

### 方式 3: 使用 pip（传统方式）

```bash
# 1. 创建虚拟环境（可选但推荐）
python -m venv .venv
source .venv/bin/activate

# 2. 安装依赖
pip install requests beautifulsoup4 markdownify pymupdf

# 3. 执行脚本
python skills/docai-web2md/tools/convert.py https://www.breezedeus.com/article/ai-agent-context-engineering
```

### 方式 4: Jina Reader API（无需安装）

```bash
# 直接使用 API，无需任何依赖
curl https://r.jina.ai/https://www.breezedeus.com/article/ai-agent-context-engineering
```

### Skill 集成与依赖回退

直接被外部 agent 调用时，仍可使用普通的 `python3` 命令。`tools/runtime.py`
会在第三方 import 之前完成运行时切换；只有找不到可用环境时才会停止，并显示
可复制的手动安装命令：

```bash
# 最后的系统 Python 回退
python3 -m pip install requests beautifulsoup4 markdownify
```

PDF 和动态页面依赖（`pymupdf`、`playwright`）仍按实际使用路径懒加载；项目 uv
环境会根据 `pyproject.toml` 一并安装这些依赖。

## 命令行使用

```bash
# 基本用法（自动优先级）
python skills/docai-web2md/tools/convert.py https://www.breezedeus.com/article/ai-agent-context-engineering

# 保存到文件
python skills/docai-web2md/tools/convert.py https://www.breezedeus.com/article/ai-agent-context-engineering -o article.md

# 纯文本模式
python skills/docai-web2md/tools/convert.py https://www.breezedeus.com/article/ai-agent-context-engineering --pure-text

# 强制使用 Python 方法（跳过 Jina/Firecrawl）
python skills/docai-web2md/tools/convert.py https://www.breezedeus.com/article/ai-agent-context-engineering --use-python
```

## 优先级架构

```
输入 URL
    ↓
arXiv? → 转换为 HTML URL
    ↓
Jina Reader API (⭐ 零安装)
    ↓ 失败
Firecrawl API (需密钥)
    ↓ 失败
Python 实现 (全能回退)
    ↓
arXiv? → 下载 PDF 提取
    ↓
普通网页 → HTML 解析
```

## 使用示例

```bash
# 静态博客（Jina Reader）
python skills/docai-web2md/tools/convert.py https://www.breezedeus.com/article/ai-agent-context-engineering

# arXiv 论文（HTML 优先，PDF 回退）
python skills/docai-web2md/tools/convert.py https://arxiv.org/abs/2601.04500v1

# 微信公众号（Jina → Python 回退）
python skills/docai-web2md/tools/convert.py https://mp.weixin.qq.com/s/1LfkYdbzymoWxdvdnKeLnA

# X Article / Twitter（正文图片优先从结构化 Article 数据恢复）
python skills/docai-web2md/tools/convert.py https://x.com/user/status/123
```

## Python API

```python
from skills.docai_web2md.tools.convert import WebToMarkdown

converter = WebToMarkdown()

# 自动优先级（推荐）
markdown = converter.convert("https://www.breezedeus.com/article/ai-agent-context-engineering")

# arXiv 自动处理（HTML → PDF）
paper = converter.convert("https://arxiv.org/abs/2601.04500v1")

# 强制 Python 方法
markdown = converter.convert("https://www.breezedeus.com/article/ai-agent-context-engineering", use_python=True)

# 纯文本输出
text = converter.convert("https://www.breezedeus.com/article/ai-agent-context-engineering", pure_text=True)
```

## 依赖说明

| 方法 | 依赖 | 说明 |
|------|------|------|
| **Jina Reader** | 无 | 只需网络连接 |
| **Firecrawl** | `FIRECRAWL_API_KEY` | 环境变量 |
| **Python 回退** | `requests`, `beautifulsoup4`, `markdownify` | 基础依赖 |
| **PDF 支持** | `pymupdf` | arXiv PDF 提取 |
| **动态页面** | `playwright` | React/Vue SPA |

## 性能参考

- **Jina Reader**: ~1-2 秒
- **Firecrawl**: ~2-5 秒
- **Python 静态**: ~1-2 秒
- **Python 动态**: ~5-10 秒
- **arXiv PDF**: ~2-5 秒

## 与 Skill 的关系

- **SKILL.md**: 指导 Claude 如何使用此工具
- **tools/convert.py**: 实际执行转换的代码
- **tools/runtime.py**: 自动发现和切换 Python/uv/虚拟环境
- **README.md**: 本文档（工具使用说明）

## 测试

```bash
# 测试 breezedeus.com 博客
python skills/docai-web2md/tools/convert.py https://www.breezedeus.com/article/ai-agent-context-engineering
```

## 许可证

MIT
