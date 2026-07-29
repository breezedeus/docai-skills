"""Tests for docai-web2md convert module."""

import sys
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

# Add the tools directory to path so we can import convert
sys.path.insert(
    0, str(Path(__file__).parent.parent / "skills" / "docai-web2md" / "tools")
)
from convert import WebToMarkdown  # noqa: E402
import runtime  # noqa: E402


class TestRuntimeBootstrap:
    """测试 CLI 在缺少第三方依赖时的运行时发现逻辑。"""

    def test_standard_library_is_available_in_current_interpreter(self):
        assert runtime.modules_available(modules=("json",))

    def test_find_project_root(self):
        script = (
            Path(__file__).parent.parent
            / "skills"
            / "docai-web2md"
            / "tools"
            / "convert.py"
        )
        assert (
            runtime.find_project_root(script) == Path(__file__).parent.parent.resolve()
        )

    @patch.object(
        runtime, "local_python_candidates", return_value=[Path("/tmp/python")]
    )
    @patch.object(runtime, "modules_available", side_effect=[False, True])
    @patch.object(runtime, "_run_with_python", return_value=7)
    def test_reexecutes_into_verified_virtualenv(
        self, run_python, _available, _candidates
    ):
        with pytest.raises(SystemExit) as exc_info:
            runtime.ensure_runtime("/tmp/convert.py", argv=("https://example.com",))

        assert exc_info.value.code == 7
        run_python.assert_called_once()

    def test_missing_dependency_message_contains_recovery_commands(self):
        message = runtime._missing_dependency_message(
            ("requests", "bs4"), Path("/tmp/docai-skills"), "uv failed"
        )
        assert "uv run --project /tmp/docai-skills" in message
        assert "python3 -m pip install requests beautifulsoup4" in message


class TestArxivURLs:
    """测试 arXiv URL 检测和转换"""

    def test_is_arxiv_abs(self):
        converter = WebToMarkdown()
        assert converter._is_arxiv("https://arxiv.org/abs/2601.04500v1")

    def test_is_arxiv_pdf(self):
        converter = WebToMarkdown()
        assert converter._is_arxiv("https://arxiv.org/pdf/2601.04500v1.pdf")

    def test_is_arxiv_html(self):
        converter = WebToMarkdown()
        assert converter._is_arxiv("https://arxiv.org/html/2601.04500v1")

    def test_is_not_arxiv(self):
        converter = WebToMarkdown()
        assert not converter._is_arxiv("https://example.com/article")

    def test_convert_abs_to_html(self):
        converter = WebToMarkdown()
        result = converter._convert_arxiv_to_html("https://arxiv.org/abs/2601.04500v1")
        assert result == "https://arxiv.org/html/2601.04500v1"

    def test_convert_pdf_to_html(self):
        converter = WebToMarkdown()
        result = converter._convert_arxiv_to_html(
            "https://arxiv.org/pdf/2601.04500v1.pdf"
        )
        assert result == "https://arxiv.org/html/2601.04500v1"

    def test_convert_html_stays(self):
        converter = WebToMarkdown()
        result = converter._convert_arxiv_to_html("https://arxiv.org/html/2601.04500v1")
        assert result == "https://arxiv.org/html/2601.04500v1"

    def test_convert_abs_to_pdf(self):
        converter = WebToMarkdown()
        result = converter._convert_arxiv_to_pdf("https://arxiv.org/abs/2601.04500v1")
        assert result == "https://arxiv.org/pdf/2601.04500v1.pdf"

    def test_convert_html_to_pdf(self):
        converter = WebToMarkdown()
        result = converter._convert_arxiv_to_pdf("https://arxiv.org/html/2601.04500v1")
        assert result == "https://arxiv.org/pdf/2601.04500v1.pdf"

    def test_convert_pdf_stays(self):
        converter = WebToMarkdown()
        url = "https://arxiv.org/pdf/2601.04500v1.pdf"
        assert converter._convert_arxiv_to_pdf(url) == url


class TestWechatDetection:
    """测试微信公众号检测"""

    def test_is_wechat(self):
        converter = WebToMarkdown()
        assert converter._is_wechat("https://mp.weixin.qq.com/s/XClh6xJmXoXbyBC9lKzPdA")

    def test_is_not_wechat(self):
        converter = WebToMarkdown()
        assert not converter._is_wechat("https://example.com/article")


class TestCleanJinaMarkdown:
    """测试 Jina Markdown 清理"""

    def test_removes_extra_newlines(self):
        converter = WebToMarkdown()
        result = converter._clean_jina_markdown("hello\n\n\n\nworld")
        assert result == "hello\n\nworld"

    def test_removes_trailing_spaces(self):
        converter = WebToMarkdown()
        result = converter._clean_jina_markdown("hello   \nworld")
        assert result == "hello\nworld"

    def test_strips_content(self):
        converter = WebToMarkdown()
        result = converter._clean_jina_markdown("  hello  ")
        assert result == "hello"


class TestTryJinaReader:
    """测试 Jina Reader 调用顺序"""

    def test_uses_official_endpoint_and_retains_images(self):
        converter = WebToMarkdown()
        response = MagicMock()
        response.raise_for_status.return_value = None
        response.text = (
            "# result from preferred endpoint\n\n"
            "This response body is intentionally long enough to pass the current check."
        )
        converter.session.get = MagicMock(return_value=response)

        result = converter._try_jina_reader("https://example.com/article", False)

        assert result.startswith("# result from preferred endpoint")
        assert (
            converter.session.get.call_args_list[0]
            .args[0]
            .startswith("https://r.jina.ai/")
        )
        headers = converter.session.get.call_args_list[0].kwargs["headers"]
        assert headers["X-Respond-With"] == "markdown"
        assert headers["X-Retain-Images"] == "all"
        assert headers["X-With-Images-Summary"] == "all"

    def test_falls_back_to_r_jinaai_cn(self):
        converter = WebToMarkdown()
        first_error = Exception("endpoint unavailable")
        response = MagicMock()
        response.raise_for_status.return_value = None
        response.text = (
            "# result from fallback endpoint\n\n"
            "This response body is intentionally long enough to pass the current check."
        )

        converter.session.get = MagicMock(side_effect=[first_error, response])

        result = converter._try_jina_reader("https://example.com/article", False)

        assert result.startswith("# result from fallback endpoint")
        assert converter.session.get.call_count == 2
        assert (
            converter.session.get.call_args_list[0]
            .args[0]
            .startswith("https://r.jina.ai/")
        )
        assert (
            converter.session.get.call_args_list[1]
            .args[0]
            .startswith("https://r.jinaai.cn/")
        )
        assert (
            converter.session.get.call_args_list[1].kwargs["headers"]["X-Retain-Images"]
            == "all"
        )


class TestXArticle:
    """测试 X Article 结构化正文和图片恢复"""

    def test_extracts_status_id(self):
        converter = WebToMarkdown()
        assert (
            converter._extract_twitter_status_id(
                "https://x.com/mem0ai/status/2079585032587694582?s=46"
            )
            == "2079585032587694582"
        )

    def test_renders_inline_images_in_block_order(self):
        converter = WebToMarkdown()
        response = MagicMock()
        response.raise_for_status.return_value = None
        response.json.return_value = {
            "tweet": {
                "article": {
                    "title": "The State of Agent Wikis",
                    "cover_media": {
                        "media_info": {
                            "original_img_url": "https://pbs.twimg.com/cover.jpg"
                        }
                    },
                    "content": {
                        "blocks": [
                            {
                                "type": "header-two",
                                "text": "The idea",
                                "entityRanges": [],
                                "inlineStyleRanges": [],
                            },
                            {
                                "type": "unstyled",
                                "text": "Read the source.",
                                "entityRanges": [],
                                "inlineStyleRanges": [],
                            },
                            {
                                "type": "atomic",
                                "text": " ",
                                "entityRanges": [{"key": 1, "length": 1, "offset": 0}],
                            },
                            {
                                "type": "unstyled",
                                "text": "Read the linked source.",
                                "entityRanges": [{"key": 2, "length": 19, "offset": 9}],
                                "inlineStyleRanges": [],
                            },
                            {
                                "type": "atomic",
                                "text": " ",
                                "entityRanges": [{"key": 3, "length": 1, "offset": 0}],
                            },
                        ],
                        "entityMap": [
                            {
                                "key": 1,
                                "value": {
                                    "type": "MEDIA",
                                    "data": {"mediaItems": [{"mediaId": "101"}]},
                                },
                            },
                            {
                                "key": 2,
                                "value": {
                                    "type": "LINK",
                                    "data": {"url": "https://example.com/source"},
                                },
                            },
                            {
                                "key": 3,
                                "value": {
                                    "type": "MEDIA",
                                    "data": {"mediaItems": [{"mediaId": "102"}]},
                                },
                            },
                        ],
                    },
                },
                "media_entities": [
                    {
                        "media_id": "101",
                        "media_info": {
                            "original_img_url": "https://pbs.twimg.com/inline-1.jpg"
                        },
                    },
                    {
                        "media_id": "102",
                        "media_info": {
                            "original_img_url": "https://pbs.twimg.com/inline-2.jpg"
                        },
                    },
                ],
            }
        }
        converter.session.get = MagicMock(return_value=response)

        result = converter._try_x_article_api(
            "https://x.com/mem0ai/status/123456789", False
        )

        assert "# The State of Agent Wikis" in result
        assert "![Article cover image](https://pbs.twimg.com/cover.jpg)" in result
        assert "![正文插图 1](https://pbs.twimg.com/inline-1.jpg)" in result
        assert "![正文插图 2](https://pbs.twimg.com/inline-2.jpg)" in result
        assert "[linked source.](https://example.com/source)" in result
        assert converter.session.get.call_args.args[0].endswith("/status/123456789")

    def test_preserves_markdown_entities_as_code_blocks(self):
        converter = WebToMarkdown()
        response = MagicMock()
        response.raise_for_status.return_value = None
        response.json.return_value = {
            "tweet": {
                "article": {
                    "title": "Code sample",
                    "content": {
                        "blocks": [
                            {
                                "type": "unstyled",
                                "text": "The implementation:",
                                "entityRanges": [],
                                "inlineStyleRanges": [],
                            },
                            {
                                "type": "atomic",
                                "text": " ",
                                "entityRanges": [{"key": 4, "length": 1, "offset": 0}],
                            },
                        ],
                        "entityMap": [
                            {
                                "key": 4,
                                "value": {
                                    "type": "MARKDOWN",
                                    "data": {
                                        "markdown": (
                                            "```python\n"
                                            "x = self.transformer.wte(idx)\n"
                                            "return x\n"
                                            "```"
                                        )
                                    },
                                    "mutability": "Mutable",
                                },
                            }
                        ],
                    },
                }
            }
        }
        converter.session.get = MagicMock(return_value=response)

        result = converter._try_x_article_api(
            "https://x.com/user/status/123456789", False
        )

        assert "```python\nx = self.transformer.wte(idx)\nreturn x\n```" in result

    def test_renders_multiline_draftjs_code_blocks(self):
        converter = WebToMarkdown()
        article = {
            "title": "Code sample",
            "content": {
                "blocks": [
                    {
                        "type": "code-block",
                        "text": "first_line()\nsecond_line()",
                        "entityRanges": [],
                        "inlineStyleRanges": [],
                    }
                ],
                "entityMap": [],
            },
        }

        result = converter._render_x_article(article, {})

        assert "    first_line()\n    second_line()" in result

    def test_non_article_falls_back(self):
        converter = WebToMarkdown()
        response = MagicMock()
        response.raise_for_status.return_value = None
        response.json.return_value = {"tweet": {"text": "normal post"}}
        converter.session.get = MagicMock(return_value=response)

        assert (
            converter._try_x_article_api("https://x.com/user/status/123", False) is None
        )


class TestURLValidation:
    """测试 URL 校验"""

    def test_invalid_url_raises(self):
        converter = WebToMarkdown()
        with pytest.raises(ValueError, match="无效的 URL"):
            converter.convert("not-a-url")

    def test_ftp_url_raises(self):
        converter = WebToMarkdown()
        with pytest.raises(ValueError, match="无效的 URL"):
            converter.convert("ftp://example.com/file")

    def test_empty_url_raises(self):
        converter = WebToMarkdown()
        with pytest.raises(ValueError, match="无效的 URL"):
            converter.convert("")


class TestDynamicSiteDetection:
    """测试动态网站检测"""

    def test_twitter_is_dynamic(self):
        converter = WebToMarkdown()
        assert converter._is_known_dynamic_site("https://x.com/user/status/123") is True

    def test_github_is_dynamic(self):
        converter = WebToMarkdown()
        assert converter._is_known_dynamic_site("https://github.com/user/repo") is True

    def test_wechat_is_not_dynamic(self):
        converter = WebToMarkdown()
        assert (
            converter._is_known_dynamic_site("https://mp.weixin.qq.com/s/abc") is False
        )

    def test_unknown_site_returns_none(self):
        converter = WebToMarkdown()
        assert converter._is_known_dynamic_site("https://example.com") is None


class TestToMarkdown:
    """测试 HTML 转 Markdown"""

    def test_basic_html(self):
        converter = WebToMarkdown()
        html = "<html><body><h1>Title</h1><p>Content</p></body></html>"
        result = converter._to_markdown(html)
        assert "Title" in result
        assert "Content" in result

    def test_wechat_article(self):
        converter = WebToMarkdown()
        html = (
            "<html><body>"
            '<h1 id="activity-name">测试文章</h1>'
            '<div id="js_content"><p>正文内容</p></div>'
            "</body></html>"
        )
        result = converter._to_markdown(html)
        assert "测试文章" in result
        assert "正文内容" in result

    def test_removes_scripts(self):
        converter = WebToMarkdown()
        html = (
            "<html><body><p>Content</p>" "<script>alert('xss')</script></body></html>"
        )
        result = converter._to_markdown(html)
        assert "alert" not in result


class TestToPlainText:
    """测试纯文本提取"""

    def test_basic_text(self):
        converter = WebToMarkdown()
        html = "<html><body><main><p>Hello World</p></main></body></html>"
        result = converter._to_plain_text(html)
        assert "Hello World" in result

    def test_no_body_fallback(self):
        converter = WebToMarkdown()
        html = "<p>Just a paragraph</p>"
        result = converter._to_plain_text(html)
        assert "Just a paragraph" in result


class TestContextManager:
    """测试上下文管理器"""

    def test_context_manager(self):
        with WebToMarkdown() as converter:
            assert converter.session is not None

    def test_session_close_called(self):
        converter = WebToMarkdown()
        converter.session = MagicMock()
        converter.__exit__(None, None, None)
        converter.session.close.assert_called_once()


class TestParallelConvert:
    """测试并行转换"""

    @patch.object(WebToMarkdown, "_try_jina_reader", return_value="# Jina")
    @patch.object(WebToMarkdown, "_try_firecrawl", return_value=None)
    @patch.object(WebToMarkdown, "_python_convert", return_value="# Python")
    @patch.object(WebToMarkdown, "_try_playwright", return_value=None)
    def test_returns_first_success(self, _pw, _py, _fc, _jina):
        converter = WebToMarkdown()
        result = converter._parallel_convert("https://example.com", False)
        assert result is not None

    @patch.object(WebToMarkdown, "_try_jina_reader", return_value=None)
    @patch.object(WebToMarkdown, "_try_firecrawl", return_value=None)
    @patch.object(WebToMarkdown, "_python_convert", return_value=None)
    @patch.object(WebToMarkdown, "_try_playwright", return_value=None)
    def test_all_fail_returns_none(self, _pw, _py, _fc, _jina):
        converter = WebToMarkdown()
        result = converter._parallel_convert("https://example.com", False)
        assert result is None

    @patch.object(WebToMarkdown, "_try_jina_reader", return_value=None)
    @patch.object(WebToMarkdown, "_try_firecrawl", return_value=None)
    @patch.object(WebToMarkdown, "_python_convert", return_value=None)
    @patch.object(WebToMarkdown, "_try_playwright", return_value="# Playwright")
    def test_playwright_fallback_succeeds(self, _pw, _py, _fc, _jina):
        converter = WebToMarkdown()
        result = converter._parallel_convert("https://example.com", False)
        assert result == "# Playwright"


class TestTryPlaywright:
    """测试 Playwright 方法"""

    @patch.object(
        WebToMarkdown,
        "_get_with_playwright",
        return_value="<html><body><h1>Title</h1><p>Content</p></body></html>",
    )
    def test_returns_markdown(self, _gp):
        converter = WebToMarkdown()
        result = converter._try_playwright("https://example.com", False)
        assert result is not None
        assert "Title" in result
        assert "Content" in result

    @patch.object(
        WebToMarkdown,
        "_get_with_playwright",
        return_value="<html><body><h1>Title</h1><p>Content</p></body></html>",
    )
    def test_returns_plain_text(self, _gp):
        converter = WebToMarkdown()
        result = converter._try_playwright("https://example.com", True)
        assert result is not None
        assert "Content" in result

    @patch.object(WebToMarkdown, "_get_with_playwright", return_value="")
    def test_empty_content_returns_none(self, _gp):
        converter = WebToMarkdown()
        result = converter._try_playwright("https://example.com", False)
        assert result is None

    @patch.object(
        WebToMarkdown,
        "_get_with_playwright",
        side_effect=ImportError("Playwright not installed"),
    )
    def test_import_error_returns_none(self, _gp):
        converter = WebToMarkdown()
        result = converter._try_playwright("https://example.com", False)
        assert result is None

    @patch.object(
        WebToMarkdown, "_get_with_playwright", side_effect=Exception("connection error")
    )
    def test_exception_returns_none(self, _gp):
        converter = WebToMarkdown()
        result = converter._try_playwright("https://example.com", False)
        assert result is None


class TestWechatRouting:
    """测试微信公众号优先级路由"""

    @patch.object(WebToMarkdown, "_try_wespy", return_value="# 微信文章")
    @patch.object(WebToMarkdown, "_try_playwright")
    def test_wechat_prefers_wespy(self, mock_playwright, mock_wespy):
        converter = WebToMarkdown()
        result = converter.convert("https://mp.weixin.qq.com/s/XClh6xJmXoXbyBC9lKzPdA")
        mock_wespy.assert_called_once()
        mock_playwright.assert_not_called()
        assert result == "# 微信文章"

    @patch.object(WebToMarkdown, "_try_wespy", return_value=None)
    @patch.object(
        WebToMarkdown, "_try_playwright", return_value="# Playwright fallback"
    )
    def test_wechat_falls_back_to_playwright(self, mock_playwright, mock_wespy):
        converter = WebToMarkdown()
        result = converter.convert("https://mp.weixin.qq.com/s/XClh6xJmXoXbyBC9lKzPdA")
        mock_wespy.assert_called_once()
        mock_playwright.assert_called_once()
        assert result == "# Playwright fallback"

    @patch.object(WebToMarkdown, "_try_wespy", return_value=None)
    @patch.object(WebToMarkdown, "_try_playwright", return_value=None)
    @patch.object(WebToMarkdown, "_python_convert", return_value="# Python fallback")
    def test_wechat_falls_back_to_python(
        self, mock_python, mock_playwright, mock_wespy
    ):
        converter = WebToMarkdown()
        result = converter.convert("https://mp.weixin.qq.com/s/XClh6xJmXoXbyBC9lKzPdA")
        mock_wespy.assert_called_once()
        mock_playwright.assert_called_once()
        mock_python.assert_called_once()
        assert result == "# Python fallback"
