# 更新日志

## 2026-07-25 - v1.4.1: 自动 Python 运行时发现

- 新增 docai-web2md 的运行时 bootstrap，自动探测项目虚拟环境、uv、Poetry、Pipenv 和 pyenv。
- 依赖缺失时不再直接因 `ModuleNotFoundError` 退出，并提供系统 Python 回退安装提示。
- 完善 uv 缓存权限异常时的临时缓存重试。

## 2026-04-04 - v1.4.0: web2summary 架构重构

### docai-web2summary 重构为纯 Skill 模式

**移除文件**：
- `skills/docai-web2summary/tools/` 整个目录（`summarize.py`、`image_generator.py`、`prompts/`、`templates/`）
- `skills/docai-web2summary/skill.json`

**核心变化**：

| 之前 | 之后 |
|------|------|
| SKILL.md 调用 Python 脚本 | SKILL.md 直接内嵌总结规范 |
| Python 脚本再调 `claude` CLI | AI agent 自己完成总结 |
| 绑定 Claude 环境 | 兼容任意 AI 环境 |
| 内置 HTML 模板渲染卡片 | 可选接入 info-card-designer |

**不再依赖**：`claude` CLI、`openai`/`anthropic`/`google-generativeai` SDK

**信息卡生成**：改用外部 skill [info-card-designer](https://github.com/joeseesun/info-card-designer)

---

## 2026-04-04 - v1.3.0: Jina Reader 优先域名切换

### Jina Reader 优先域名调整

**修改文件**: `skills/docai-web2md/tools/convert.py`

Jina Reader 优先使用 `https://r.jinaai.cn`，如果不可用则自动回退到原来的 `https://r.jina.ai`。

### 测试

- 新增单元测试覆盖首选域名和回退路径
- 定向测试通过

---

## 2026-02-20 - v1.2.0: 新增 Playwright 并行方法 & 微信公众号优化

### Playwright 作为第四并行获取方法

**修改文件**: `skills/docai-web2md/tools/convert.py`

将 Playwright 从内部实现细节提升为独立的并行方法 `_try_playwright`，与 Jina Reader、Firecrawl、Python 并列，并行竞速取最快成功的结果。

**并行方法（四路）**：
1. Jina Reader API（最快，零安装）
2. Firecrawl API（需要密钥）
3. Python/requests（静态页面）
4. Playwright（JS 渲染，新增）

### 微信公众号优化

**问题**: 微信公众号文章依赖 JavaScript 渲染，纯 `requests` 方法经常无法获取内容。

**解决方案**: 微信公众号优先使用 Playwright（自动设置移动端 User-Agent），失败再回退到 Python 方法。

```python
# 之前: WeChat → _python_convert（requests，经常失败）
# 之后: WeChat → _try_playwright（移动端 UA）→ _python_convert（回退）
```

### 测试

- 新增 8 个单元测试，覆盖 `_try_playwright` 及微信路由逻辑
- 全部 39 个测试通过

---

## 2026-02-20 - v1.1.0: 架构优化 & 自适应总结

### 并行获取加速

**修改文件**: `skills/docai-web2md/tools/convert.py`

将串行级联（Jina → Firecrawl → Python）改为 `ThreadPoolExecutor` 并行发起，取最快成功的结果。

**性能提升**：
- Jina 失败时：17-20s → 2-5s
- 全部失败时：75s → ~15s
- 超时值全面缩短（Jina 15→8s, Firecrawl 30→10s, requests 30→15s）

### Bug 修复与安全加固

- 裸 `except:` → `except Exception:`，避免捕获 KeyboardInterrupt
- `_to_plain_text` 添加 None 守卫，防止无 body 时崩溃
- `requests.Session` 添加上下文管理器，防止连接泄漏
- `"python"` → `sys.executable`，修复虚拟环境下 subprocess 调用
- 删除重复的 `h1#activity-name` 选择器
- 删除未使用的 `run_ai_summary()` 方法和 `output` 参数

### 健壮性提升

- URL 入口校验（scheme + netloc）
- HTTPAdapter 重试策略（429/5xx，最多 2 次，指数退避）
- PDF 检测同时检查 Content-Type 和 URL 后缀
- AI 总结前内容截断保护（上限 100,000 字符）
- PDF 处理合并为 `_process_pdf()`，只打开一次文档

### 代码质量

- `print(stderr)` 全部替换为 `logging` 模块
- `_needs_browser` 拆分为 `_is_known_dynamic_site`（纯函数）+ `_probe_for_spa`（网络调用）
- 总结 prompt 提取到 `prompts/summary_prompt.txt` 模板文件

### 自适应总结结构

**修改文件**: `skills/docai-web2summary/tools/prompts/summary_prompt.txt`

总结 prompt 从固定结构改为 AI 自判断内容类型，根据类型选择对应的总结结构：

| 类型 | 适用场景 |
|------|---------|
| 技术论文/研究 | arXiv、技术博客、算法介绍 |
| 新闻报道 | 行业新闻、公司动态、政策发布 |
| 教程/指南 | 编程教程、How-to、最佳实践 |
| 产品发布/评测 | 产品发布、功能更新、工具推荐 |
| AI 行业动态 | AI Newsletter、模型发布、趋势分析 |
| 通用 | 博客、随笔、访谈、其他 |

### 测试与 CI

- 新增 `tests/` 目录，37 个单元测试
- 新增 `.github/workflows/ci.yml`：ruff + black + pytest（Python 3.11/3.12）

---

## 2026-01-11 - v1.0.2: 微信公众号特殊处理 & Skill 定义优化

### 微信公众号特殊处理

**修改文件**: `skills/docai-web2md/tools/convert.py`

**问题**: Jina Reader 对微信公众号文章支持不佳，导致转换结果不理想。

**解决方案**: 添加微信公众号检测，直接使用 Python 方法。

```python
# 新增方法
def _is_wechat(self, url):
    return 'weixin.qq.com' in url

# 转换流程修改
def convert(self, url, ...):
    # arXiv 特殊处理
    if self._is_arxiv(url):
        url = self._convert_arxiv_to_html(url)

    # 微信公众号：直接 Python 方法 ⭐
    if self._is_wechat(url):
        return self._python_convert(url, pure_text)

    # 其他网站：优先级方法
    ...
```

**转换流程**:
```
输入 URL
    ↓
是 arXiv? → HTML URL
    ↓
是微信公众号? → Python 直接处理 ⭐
    ↓
尝试 Jina Reader (快速)
    ↓ (失败)
尝试 Firecrawl (需要密钥)
    ↓ (失败)
Python 回退
```

**影响**:
- ✅ 微信公众号转换质量提升
- ✅ 避免无效的 Jina Reader 尝试
- ✅ 节省时间（15秒超时 → 直接处理）

### Skill 定义优化

**修改文件**:
- `skills/docai-web2md/SKILL.md` (320 → 64 行)
- `skills/docai-web2summary/SKILL.md` (301 → 72 行)

**优化内容**:
1. **Description 简化**: 从技术细节改为触发条件
2. **Quick Action 顶部**: 直接给出执行命令
3. **精简结构**: 移除冗余文档，保留核心信息
4. **触发词优化**: 包含中英文关键词

**效果**:
- 更容易被 Claude Code 识别并执行
- 减少"显示文档而不执行"的情况
- 提高触发准确率

---

## 2026-01-11 - Skill 定义优化

### 优化内容

针对 Claude Code skill 触发机制，优化了两个 SKILL.md 文件：

#### 1. docai-web2summary/SKILL.md

**问题**：
- 原 description 过长（包含太多技术细节）
- Claude 倾向于"解释"skill而不是"执行"
- 缺少明确的触发指令

**优化后**：
```yaml
---
name: docai-web2summary
description: Use when needing to summarize web content. Runs summarize.py to convert URL to Markdown and generate structured AI summary...
---
```

**关键改进**：
- ✅ 简短明确的 description
- ✅ 包含触发关键词："summarize", "总结"
- ✅ 明确说明会执行脚本
- ✅ 从 301 行精简到 73 行
- ✅ 保留所有核心功能

#### 2. docai-web2md/SKILL.md

**优化后**：
```yaml
---
name: docai-web2md
description: Use when needing to convert web pages to Markdown format. Uses priority-based approach...
---
```

**关键改进**：
- ✅ 简短明确的 description
- ✅ 包含触发关键词："convert", "转成"
- ✅ 从 320 行精简到 65 行
- ✅ 保留优先级方法说明

### 优化原则

1. **Description 长度**：控制在 1-2 句话内
2. **触发词**：包含用户常用的中英文关键词
3. **明确行动**：说明会执行什么脚本
4. **精简内容**：只保留核心信息
5. **快速参考**：Quick Action 部分放在最前面

### 使用建议

**直接执行脚本（推荐）**：
```bash
# 总结
python skills/docai-web2summary/tools/summarize.py <URL>

# 转换
python skills/docai-web2md/tools/convert.py <URL>
```

**通过 Skill 触发**：
```
用户: "总结这个链接：https://example.com"
Claude: (读取 SKILL.md → 执行脚本)
```

### 测试结果

优化后的 skill 定义更符合 Claude Code 的触发机制，能够：
- 更容易被识别为可执行技能
- 减少显示文档而不执行的情况
- 提供清晰的执行路径

---

## 之前更新

### 技能重命名
- `docai-convert2md` → `docai-web2md`
- `docai-urlsummarizer` → `docai-web2summary`

### 文档优化
- README.md 重新排序（GitHub Marketplace 优先）
- 删除冗余文件（QUICKSTART.md, MARKETPLACE_CONFIG.md）
- 创建 UV_ENVIRONMENT.md 详细说明
- 更新所有交叉引用

### Marketplace 配置
```json
{
  "source": "./",
  "skills": ["./skills/docai-web2md", "./skills/docai-web2summary"]
}
```
