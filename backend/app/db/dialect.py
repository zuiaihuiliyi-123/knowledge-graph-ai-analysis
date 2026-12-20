"""关系型数据库方言层：SQLite（默认）与 MySQL 双后端的 SQL 翻译。

设计原则：
- **SQLite 路径零改动**：`settings.DB_BACKEND != "mysql"` 时所有函数原样返回输入；
- DML 在**执行时**翻译（connection.py 的适配器统一调用 `translate_dml`），
  repositories / services 的手写 SQL 一行不改；
- DDL 在**建表时**翻译（`mysql_schema_statements()` 把 schema.py 的 SQLite DDL
  转成 MySQL 方言），不复制第二份 DDL，避免「新建库」与「迁移库」定义漂移。

MySQL 方言差异的处理口径：
| SQLite                          | MySQL |
|---|---|
| `?` 占位符                       | `%s`（PyMySQL） |
| `INSERT OR IGNORE INTO`          | `INSERT IGNORE INTO` |
| `INSERT OR REPLACE INTO`         | `REPLACE INTO` |
| `ON CONFLICT(cols) DO UPDATE SET x = excluded.x` | `ON DUPLICATE KEY UPDATE x = VALUES(x)`（冲突键由唯一索引决定，列清单省略） |
| `datetime('now','localtime')`    | `DATE_FORMAT(NOW(), '%Y-%m-%d %H:%i:%S')`（保持「字符串时间戳」口径，Python 侧有字符串比较） |
| `RANDOM()`                       | `RAND()`（随机出题排序用；MySQL 无 RANDOM 函数） |
| `datetime('now','localtime', ?)`（参数如 '-7 days'） | `DATE_SUB(NOW(), INTERVAL n DAY)` 的等价表达式 |
| `INTEGER PRIMARY KEY AUTOINCREMENT` | `BIGINT NOT NULL AUTO_INCREMENT PRIMARY KEY` |
| 部分唯一索引 `WHERE is_primary=1` | 函数索引 `((CASE WHEN is_primary=1 THEN question_id ELSE NULL END))` |
| TEXT 列参与索引/唯一约束          | VARCHAR(191)（utf8mb4 索引长度上限 3072 字节） |
| 时间列（*_at）                   | VARCHAR(32)（存 'YYYY-MM-DD HH:MM:SS' 字符串，与应用层字符串比较语义一致） |
"""
import re

from ..core.config import settings
from .schema import _SCHEMA_SQL

# MySQL utf8mb4 索引长度上限 3072 字节：VARCHAR(191) × 4 = 764B，复合索引内多列叠加也安全
_INDEXED_TEXT_WIDTH = 191
_TIMESTAMP_WIDTH = 32
# 秒用 %S（与 %s 等价）：小写 %s 会被 PyMySQL 当成参数占位符，与 escape_percent 冲突
_TIMESTAMP_EXPR = "DATE_FORMAT(NOW(), '%Y-%m-%d %H:%i:%S')"


def is_mysql() -> bool:
    """当前是否 MySQL 后端（每次读 settings，便于测试 monkeypatch）"""
    return getattr(settings, "DB_BACKEND", "sqlite") == "mysql"


# ---------- DML 翻译（执行时） ----------

_RE_INSERT_OR_IGNORE = re.compile(r"INSERT\s+OR\s+IGNORE\s+INTO", re.IGNORECASE)
_RE_INSERT_OR_REPLACE = re.compile(r"INSERT\s+OR\s+REPLACE\s+INTO", re.IGNORECASE)
_RE_ON_CONFLICT = re.compile(
    r"ON\s+CONFLICT\s*\([^)]*\)\s*DO\s+UPDATE\s+SET", re.IGNORECASE)
_RE_EXCLUDED = re.compile(r"\bexcluded\.(\w+)", re.IGNORECASE)
_RE_NOW_MODIFIER = re.compile(
    r"datetime\(\s*'now'\s*,\s*'localtime'\s*,\s*\?\s*\)", re.IGNORECASE)
_RE_NOW = re.compile(r"datetime\(\s*'now'\s*,\s*'localtime'\s*\)", re.IGNORECASE)
_RE_CREATE_INDEX_IF_NOT_EXISTS = re.compile(
    r"CREATE\s+(UNIQUE\s+)?INDEX\s+IF\s+NOT\s+EXISTS\s+", re.IGNORECASE)
# SQLite 的随机函数是 RANDOM()，MySQL 是 RAND()；出题查询（list_practice_questions）
# 依赖它做随机排序，漏译会在 MySQL 下直接语法错误（1064）。
_RE_RANDOM_FUNC = re.compile(r"\bRANDOM\s*\(\s*\)", re.IGNORECASE)

# datetime('now','localtime', ?) 的 MySQL 等价：参数形如 '-7 days'（SQLite modifier）。
# SUBSTRING_INDEX 取数值部分 '-7'，0-(-7)=7，再 DATE_SUB 回推 7 天。
_DAYS_AGO_EXPR = (
    "DATE_FORMAT(DATE_SUB(NOW(), INTERVAL "
    "(0 - CAST(SUBSTRING_INDEX(%s, ' ', 1) AS SIGNED)) DAY), "
    "'%Y-%m-%d %H:%i:%S')"
)


def translate_dml(sql: str) -> str:
    """把 SQLite 方言的 DML 翻译成 MySQL 方言；SQLite 后端原样返回。

    只在执行路径调用（connection 适配器），repositories 的手写 SQL 不需要感知后端。
    """
    if not is_mysql():
        return sql
    s = sql
    s = _RE_INSERT_OR_IGNORE.sub("INSERT IGNORE INTO", s)
    s = _RE_INSERT_OR_REPLACE.sub("REPLACE INTO", s)
    # ON CONFLICT(列清单) DO UPDATE SET → ON DUPLICATE KEY UPDATE
    # （MySQL 由唯一索引判定冲突，不接受列清单；excluded.x → VALUES(x)）
    s = _RE_ON_CONFLICT.sub("ON DUPLICATE KEY UPDATE", s)
    s = _RE_EXCLUDED.sub(r"VALUES(\1)", s)
    s = _RE_NOW_MODIFIER.sub(_DAYS_AGO_EXPR, s)
    s = _RE_NOW.sub(_TIMESTAMP_EXPR, s)
    # MySQL（8.0）不支持 CREATE INDEX IF NOT EXISTS，存在性由 migrations 层检查
    s = _RE_CREATE_INDEX_IF_NOT_EXISTS.sub(r"CREATE \1INDEX ", s)
    s = _RE_RANDOM_FUNC.sub("RAND()", s)
    # 占位符最后统一替换：本项目 SQL 字符串内无字面 '?'（LIKE 模式走参数），安全
    s = s.replace("?", "%s")
    return s


# ---------- DDL 翻译（建表时） ----------

_RE_TABLE_NAME = re.compile(r"CREATE\s+TABLE\s+(?:IF\s+NOT\s+EXISTS\s+)?(\w+)", re.IGNORECASE)
_RE_INDEX_STMT = re.compile(
    r"CREATE\s+(UNIQUE\s+)?INDEX\s+(?:IF\s+NOT\s+EXISTS\s+)?(\w+)\s+ON\s+(\w+)\s*\(([^)]*)\)",
    re.IGNORECASE)
_RE_INDEX_PARTIAL = re.compile(r"\)\s*WHERE\s+(.+?);?\s*$", re.IGNORECASE | re.DOTALL)
_CONSTRAINT_STARTERS = ("PRIMARY KEY", "FOREIGN KEY", "UNIQUE", "CHECK", "CONSTRAINT")
_RE_INLINE_AUTONINC = re.compile(
    r"\bINTEGER\s+PRIMARY\s+KEY\s+AUTOINCREMENT\b", re.IGNORECASE)
_RE_NOW_DEFAULT = re.compile(
    r"DEFAULT\s*\(\s*datetime\(\s*'now'\s*,\s*'localtime'\s*\)\s*\)", re.IGNORECASE)
# MySQL 不允许 TEXT/BLOB 列使用**字面量**默认值（1091/1101）：
# `TEXT NOT NULL DEFAULT 'PENDING'` 在 SQLite 合法，在 MySQL 建表直接失败。
# 这类列基本都是短枚举（parse_status / role / source …），转 VARCHAR(191) 即可。
# 只匹配非 NULL 默认值：`DEFAULT NULL` 对 TEXT 列是合法的。
_RE_DEFAULT_LITERAL = re.compile(r"\bDEFAULT\b(?!\s+NULL\b)", re.IGNORECASE)


def _collect_indexed_columns(table_ddl: str, index_sqls: list) -> set:
    """收集该表参与 PRIMARY KEY / UNIQUE / FOREIGN KEY / CREATE INDEX 的列名。

    这些列若是 TEXT 必须改成 VARCHAR：MySQL 对索引列有长度上限，裸 TEXT 不能索引。
    """
    cols = set()
    # 表级约束：UNIQUE (a, b) / PRIMARY KEY (a, b) / FOREIGN KEY (a) ...
    for m in re.finditer(
            r"(?:UNIQUE|PRIMARY\s+KEY|FOREIGN\s+KEY)\s*\(([^)]*)\)", table_ddl, re.IGNORECASE):
        for c in m.group(1).split(","):
            cols.add(c.strip().strip("`"))
    for idx_sql in index_sqls:
        m = _RE_INDEX_STMT.search(idx_sql)
        if m:
            for c in m.group(4).split(","):
                cols.add(c.strip().strip("`"))
    return cols


def _translate_column_line(line: str, indexed_cols: set) -> str:
    """翻译一行列定义（SQLite → MySQL）。"""
    s = line
    # INTEGER PRIMARY KEY AUTOINCREMENT → BIGINT AUTO_INCREMENT 主键
    if _RE_INLINE_AUTONINC.search(s):
        s = _RE_INLINE_AUTONINC.sub("BIGINT NOT NULL AUTO_INCREMENT PRIMARY KEY", s)
        return _RE_NOW_DEFAULT.sub(f"DEFAULT ({_TIMESTAMP_EXPR})", s)
    col = s.strip().split(None, 1)[0].strip("`") if s.strip() else ""
    is_timestamp = col.endswith("_at")
    # 类型映射（只替换列定义的第一个类型 token；CHECK/默认值等其余部分原样保留）
    if re.search(r"\bINTEGER\b", s):
        s = re.sub(r"\bINTEGER\b", "BIGINT", s, count=1)
    elif re.search(r"\bREAL\b", s):
        s = re.sub(r"\bREAL\b", "DOUBLE", s, count=1)
    elif re.search(r"\bTEXT\b", s):
        if is_timestamp:
            replacement = f"VARCHAR({_TIMESTAMP_WIDTH})"
        elif (col in indexed_cols or "UNIQUE" in s.upper() or "PRIMARY KEY" in s.upper()
              or _RE_DEFAULT_LITERAL.search(s)):
            replacement = f"VARCHAR({_INDEXED_TEXT_WIDTH})"
        else:
            replacement = "TEXT"
        s = re.sub(r"\bTEXT\b", replacement, s, count=1)
    s = _RE_NOW_DEFAULT.sub(f"DEFAULT ({_TIMESTAMP_EXPR})", s)
    return s


def _translate_table_ddl(ddl: str, index_sqls: list) -> str:
    """翻译一条 CREATE TABLE DDL（含表级约束），尾部补 InnoDB/utf8mb4。"""
    indexed_cols = _collect_indexed_columns(ddl, index_sqls)
    out_lines = []
    for raw in ddl.splitlines():
        stripped = raw.strip()
        # 纯注释行与空行：MySQL 支持 `-- ` 行注释，但剥离更稳妥（避免极端解析差异）
        if not stripped or stripped.startswith("--"):
            continue
        # 去掉行尾注释后判断内容
        body = re.sub(r"\s*--.*$", "", raw).rstrip()
        if not body.strip():
            continue
        content = body.strip()
        upper = content.upper()
        if upper.startswith("CREATE TABLE"):
            out_lines.append(body)
        elif upper.startswith(_CONSTRAINT_STARTERS):
            out_lines.append(body)          # 表级约束原样保留（MySQL 8.0.16+ 强制 CHECK）
        elif content.startswith(")"):
            continue                          # 收尾括号统一在最后补
        else:
            out_lines.append(_translate_column_line(body, indexed_cols))
    inner = "\n".join(out_lines)
    return (f"{inner}\n"
            f") ENGINE=InnoDB DEFAULT CHARSET=utf8mb4")


def _translate_index_stmt(stmt: str) -> str:
    """翻译一条 CREATE INDEX：剥掉 IF NOT EXISTS；部分唯一索引转函数索引。"""
    s = _RE_CREATE_INDEX_IF_NOT_EXISTS.sub(r"CREATE \1INDEX ", stmt).rstrip().rstrip(";")
    m = _RE_INDEX_PARTIAL.search(s)
    if m:
        # SQLite 部分唯一索引（WHERE is_primary = 1）→ MySQL 8 函数索引：
        # 只对 is_primary=1 的行产生非 NULL 键值，多行 NULL 不参与唯一约束
        where = m.group(1).strip()
        s = s[:m.start()] + ")"
        base = _RE_INDEX_STMT.search(s)
        if base and "is_primary" in where:
            s = (f"CREATE UNIQUE INDEX {base.group(2)} ON {base.group(3)} "
                 f"((CASE WHEN is_primary = 1 THEN {base.group(4).strip()} ELSE NULL END))")
    return s


def escape_percent(sql: str) -> str:
    """把非占位符的 `%` 转义为 `%%`（仅带参数执行时调用）。

    translate_dml 生成的 `DATE_FORMAT(NOW(), '%Y-%m-%d %H:%i:%S')` 含字面量 %；
    PyMySQL 在 args 非空时会执行 `query % args`，未转义的字面 % 会抛
    `ValueError: unsupported format character 'Y'`。参数为空时传 None 不格式化，
    故不需要转义。
    """
    return re.sub(r"%(?!s)", "%%", sql)


def translate_column_decl(decl: str, indexed: bool = False) -> str:
    """翻译迁移里 `ALTER TABLE ... ADD COLUMN` 的列声明（SQLite 路径原样返回）。

    DML 翻译走不到 DDL，但 MySQL 对 ALTER 的列声明有两条硬约束：
    - TEXT 列不能带字面量默认值（`TEXT NOT NULL DEFAULT 'PENDING'` → 1101）；
    - 参与索引的 TEXT 列必须给出长度。
    迁移动态补的这类列都是短枚举/短码，统一转 VARCHAR(191)。
    """
    if not is_mysql() or not re.search(r"\bTEXT\b", decl):
        return decl
    if indexed or _RE_DEFAULT_LITERAL.search(decl):
        return re.sub(r"\bTEXT\b", f"VARCHAR({_INDEXED_TEXT_WIDTH})", decl, count=1)
    return decl


def mysql_schema_statements() -> list:
    """把 _SCHEMA_SQL（SQLite 方言）整体翻译为 MySQL 方言的语句列表（幂等顺序执行）。"""
    # 第一遍：按表分组（CREATE TABLE 与其后的 CREATE INDEX 语句）
    groups = []          # [(table_ddl, [index_sql, ...])]
    for stmt in _SCHEMA_SQL:
        if re.search(r"CREATE\s+TABLE", stmt, re.IGNORECASE):
            groups.append([stmt, []])
        elif re.search(r"CREATE\s+(?:UNIQUE\s+)?INDEX", stmt, re.IGNORECASE):
            groups[-1][1].append(stmt)
        else:  # pragma: no cover - 防御：schema 列表出现新语句形态时显式报错
            raise ValueError(f"无法归类的 schema 语句: {stmt[:60]}")
    out = []
    for table_ddl, index_sqls in groups:
        out.append(_translate_table_ddl(table_ddl, index_sqls))
        for idx in index_sqls:
            out.append(_translate_index_stmt(idx))
    return out
