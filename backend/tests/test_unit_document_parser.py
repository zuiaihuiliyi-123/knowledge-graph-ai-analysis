"""单元测试：services/document_parser.py 文档解析（TXT/MD 路径 + 分发与降级）"""
import asyncio

import pytest

from app.services.document_parser import DocumentParser


def _run(coro):
    return asyncio.run(coro)


class TestDispatch:
    def test_unsupported_extension_raises(self, tmp_path):
        f = tmp_path / "notes.xyz"
        f.write_text("hello", encoding="utf-8")
        with pytest.raises(ValueError, match="不支持的文件格式"):
            _run(DocumentParser.parse(str(f)))

    def test_supported_extensions_declared(self):
        assert DocumentParser.SUPPORTED_EXTENSIONS == {".pdf", ".txt", ".md", ".docx"}


class TestParseText:
    def test_utf8_txt(self, tmp_path):
        f = tmp_path / "a.txt"
        f.write_text("第一章 数据结构\n链表与数组", encoding="utf-8")
        text = _run(DocumentParser.parse(str(f)))
        assert "数据结构" in text

    def test_md_parsed_as_text(self, tmp_path):
        f = tmp_path / "b.md"
        f.write_text("# 标题\n\n正文内容", encoding="utf-8")
        text = _run(DocumentParser.parse(str(f)))
        assert "正文内容" in text

    def test_gb18030_fallback(self, tmp_path):
        """GB 系编码文件：utf-8 解码失败后回退 gb18030，不产生乱码"""
        f = tmp_path / "legacy.txt"
        f.write_bytes("数据结构导论 顺序表与链表".encode("gb18030"))
        text = _run(DocumentParser.parse(str(f)))
        assert "数据结构导论" in text

    def test_extension_case_insensitive(self, tmp_path):
        f = tmp_path / "UPPER.TXT"
        f.write_text("大写扩展名", encoding="utf-8")
        assert "大写扩展名" in _run(DocumentParser.parse(str(f)))


class TestParseToChunks:
    def test_min_chunk_chars_filters_short_blocks(self, tmp_path):
        f = tmp_path / "c.md"
        f.write_text(
            "# 第一章\n这是足够长的正文内容，用来通过最小长度过滤，"
            "继续补充一些文字让它超过阈值。\n\n# 短\n短",
            encoding="utf-8")
        chunks = _run(DocumentParser.parse_to_chunks(str(f), min_chunk_chars=20))
        assert len(chunks) >= 1
        for c in chunks:
            assert len(c["content"].strip()) >= 20

    def test_chunks_have_title_and_content(self, tmp_path):
        f = tmp_path / "d.txt"
        f.write_text("第一章 绪论\n本章介绍课程的基本内容与目标，"
                     "并且确保这一块文字长度超过二十个字符。", encoding="utf-8")
        chunks = _run(DocumentParser.parse_to_chunks(str(f)))
        assert all("title" in c and "content" in c for c in chunks)
