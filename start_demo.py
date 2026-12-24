"""本机独立演示库。首次启动填充数据，后续启动保留操作记录。"""

import os
import secrets
import sys
import time
from pathlib import Path

import uvicorn

backend = Path(__file__).resolve().parent / "backend"
os.chdir(backend)
sys.path.insert(0, str(backend))
root = backend / "data" / "learning_demo"
(root / "uploads").mkdir(parents=True, exist_ok=True)
os.environ.update(
    DB_BACKEND="sqlite",
    SQLITE_DB_PATH=str(root / "demo.db"),
    UPLOAD_DIR=str(root / "uploads"),
    AVATAR_DIR=str(root / "avatars"),
    BACKUP_DIR=str(root / "backups"),
    EXTRACT_CACHE_DIR=str(root / "cache"),
    TASK_STATE_DIR=str(root / "tasks"),
    SECRET_KEY=secrets.token_hex(32),
    NEO4J_URI="bolt://127.0.0.1:1",
    NEO4J_PASSWORD="unavailable",
    RESUME_ON_STARTUP="0",
    RECONCILE_ON_STARTUP="0",
    AUTO_BACKUP="0",
    FRONTEND_DIST="../frontend-vue/dist",
    LLM_API_KEY="",
    EMBEDDING_API_KEY="",
    LLM_API_BASE="http://127.0.0.1:1",
    EMBEDDING_API_BASE="http://127.0.0.1:1",
    TASK_QUEUE="local",
    CACHE_BACKEND="memory",
    TEACHER_INVITE_CODE=secrets.token_hex(16),
    DEFAULT_ADMIN_PASSWORD=secrets.token_hex(24),
    DEFAULT_TEACHER_PASSWORD=secrets.token_hex(24),
)
from app.core.sql_database import sql_db as db
from app.core.security import hash_password
from app.main import app
from fastapi.responses import JSONResponse
from app.core.response import error

app.state.learning_demo = True


@app.middleware("http")
async def demo_capabilities(request, call_next):
    """独立库只有学习样例，避免深链或旧客户端触发真实检索。"""
    if request.url.path.startswith(("/api/v1/qa/", "/api/v1/graph/")):
        return JSONResponse(error(3000, "独立演示版未启用图谱与智能问答，请使用完整版。"))
    return await call_next(request)


if Path(db.db_path).resolve() != root / "demo.db":
    raise RuntimeError("演示库路径异常")
db.init_tables()

from app.api.study import edge_provider

topics = {
    "数据结构与算法": [
        ("栈的基本性质", "栈只允许从栈顶插入和删除。依次压入 A、B、C 后，先弹出 C。"),
        ("队列操作", "队尾入队，队首出队。依次入队 A、B、C 后，先出队 A。"),
        ("线性结构", "线性表中的元素按先后次序排列。栈和队列都是操作受限的线性表。"),
        ("循环队列", "数组长度为 n 时，队尾下标按 (rear+1) % n 前进。留一个空位可区分队满和队空。"),
        ("广度优先搜索", "以起点入队，每次弹出队首，把尚未访问的邻居标记并入队，逐层遍历图。"),
    ],
    "大学物理": [
        ("速度", "速度是位移对时间的变化率，方向与运动轨迹相切。"),
        ("加速度", "加速度是速度对时间的变化率。"),
    ],
    "Python 程序设计": [
        ("函数调用", "每次调用都有独立的局部变量。"),
        ("递归边界", "递归必须走向终止条件。例如阶乘在 n=0 时返回 1。"),
    ],
}


def seed():
    pw = hash_password("demo123456")
    t = db.create_user("demo_teacher", pw, "teacher", "陈老师")
    s = db.create_user("demo_student", pw, "student", "张同学")
    db.create_user("empty_student", pw, "student", "新同学")

    def course(name, doc):
        c = db.create_course(name, t, tenant_id=1)
        db.upsert_membership(c, s, status="approved")
        file = root / "uploads" / doc
        file.write_text(name + "\n\n" + "\n\n".join(k + "\n" + v for k, v in topics[name]), encoding="utf8")
        d = db.create_document(c, t, doc, "TXT", file.stat().st_size, file_path=str(file))
        db.update_document(
            d,
            parse_status="PARSED",
            extract_status="COMPLETED",
            entity_count=len(topics[name]),
            relation_count=len(topics[name]) - 1,
        )
        db.upsert_kp_text_batch(
            c,
            [
                dict(kp_id="kp" + str(i), name=k, description=v, document_id=d)
                for i, (k, v) in enumerate(topics[name], 1)
            ],
        )
        return c, d

    c, d = course("数据结构与算法", "第三章 栈与队列.txt")
    b, e = course("大学物理", "第二章 运动学基础.txt")
    a, f = course("Python 程序设计", "第一章 函数与递归.txt")
    q1 = db.create_question(c, d, "kp1", "JUDGE", "栈是一种后进先出的数据结构。", [], "true", created_by=t)
    q2 = db.create_question(c, d, "kp2", "ESSAY", "举例说明队列的应用场景。", [], "排队", created_by=t)
    q3 = db.create_question(
        c,
        d,
        "kp2",
        "SINGLE",
        "以下哪个操作从队首取出元素？",
        [{"key": "A", "text": "入队"}, {"key": "B", "text": "出队"}],
        "B",
        created_by=t,
    )
    q4 = db.create_question(
        c,
        d,
        "kp3",
        "MULTI",
        "下列哪些是线性结构？",
        [{"key": "A", "text": "栈"}, {"key": "B", "text": "队列"}],
        ["A", "B"],
        created_by=t,
    )
    q5 = db.create_question(
        c,
        d,
        "kp1",
        "FILL",
        "栈的两个主要操作是____和____。",
        [
            {"key": "1", "label": "第一空", "hint": "", "score": 50, "answer": "入栈"},
            {"key": "2", "label": "第二空", "hint": "", "score": 50, "answer": "出栈"},
        ],
        {"1": "入栈", "2": "出栈"},
        created_by=t,
    )
    q6 = db.create_question(b, e, "kp1", "JUDGE", "速度是矢量。", [], "true", created_by=t)
    q7 = db.create_question(a, f, "kp2", "ESSAY", "写出递归函数的终止条件", [], "边界", created_by=t)
    uids = []
    for i in range(12):
        uid = (
            s
            if i == 0
            else db.create_user(
                "pupil" + str(i),
                pw,
                "student",
                [
                    "张同学",
                    "李雨欣",
                    "陈思远",
                    "周扬",
                    "林清",
                    "罗翔宇",
                    "许月",
                    "朱辰",
                    "熊然",
                    "张子涵",
                    "王琪",
                    "赵小可",
                ][i],
            )
        )
        for cid in (c, b, a):
            db.upsert_membership(cid, uid, status="approved")
        uids.append(uid)
    now = int(time.time())
    id1 = db.publish_study_task(c, t, "栈与队列 · 课后练习", now + 12700, [q1, q3, q4, q5, q2])
    id2 = db.publish_study_task(b, t, "运动学基础自测", now + 109800, [q6])
    for val in (False, True, False):
        db.add_answer_record(s, c, d, q1, "true" if val else "false", val, score=100 if val else 0)
    r = db.add_answer_record(s, a, f, q7, "当 n 小于等于 1 时结束递归。", False, grade_status="PENDING")
    db.grade_answer_record(r, 85, True, t, "思路正确，注意补充边界条件的说明。")

    id3 = db.publish_study_task(a, t, "函数与递归 · 编程练习", now + 210000, [q7])
    for i, uid in enumerate(uids):
        if i < 10:
            db.add_answer_record(uid, b, e, q6, "true", True, score=100, task_id=id2)
        if i < 4:
            db.add_answer_record(uid, a, f, q7, "需要递归边界。", False, grade_status="PENDING", task_id=id3)
        if i < 9:
            db.add_answer_record(
                uid, c, d, q1, "false" if i < 3 else "true", i >= 3, score=100 if i >= 3 else 0, task_id=id1
            )
        if i < 7:
            db.add_answer_record(uid, c, d, q3, "B", True, score=100, task_id=id1)
            db.add_answer_record(uid, c, d, q4, ["A"], False, score=0, task_id=id1)
            if i == 0:
                continue
            db.add_answer_record(uid, c, d, q5, {"1": "入栈", "2": "出栈"}, False, grade_status="PENDING", task_id=id1)
            db.add_answer_record(
                uid, c, d, q2, "银行取号，按照到达先后顺序依次办理业务。", False, grade_status="PENDING", task_id=id1
            )
    db.create_question(c, d, "kp4", "JUDGE", "循环队列的队尾下标可用取模操作回到数组开头。", [], "true", created_by=t)
    db.upsert_learning_record(s, c, d, "kp4", status="LEARNING", mastery_level=50, kp_name="循环队列")
    db.create_question(c, d, "kp5", "JUDGE", "广度优先搜索通常用队列维护待访问节点。", [], "true", created_by=t)
    for cid, title, content in [
        (
            c,
            "周三实验课 · 队列模拟",
            "请在上课前完成栈与队列练习。实验课将用循环队列模拟校园打印机排队，请带上状态变化表。",
        ),
        (a, "递归作业答疑", "本周五下午在计算机楼 302 答疑。请准备一个递归边界条件的反例。"),
    ]:
        db._execute(
            "INSERT INTO t_announcement(course_id,author_id,title,content,created_ts) VALUES(?,?,?,?,?)",
            (cid, t, title, content, now),
        )
    db._execute("UPDATE t_task_student SET reminded=? WHERE task_id=? AND user_id=?", (now, id3, uids[5]))


if not db.get_user_by_username("demo_teacher"):
    seed()
else:
    # 只顺延演示账号的过期示例作业，保留实际操作、发布和提交记录。
    for title, delta in [("栈与队列 · 课后练习", 12700), ("运动学基础自测", 109800), ("函数与递归 · 编程练习", 210000)]:
        now = int(time.time())
        db._execute(
            """UPDATE t_study_task SET due_ts=? WHERE title=? AND due_ts<=?
                    AND task_id IN (1,2,3)""",
            (now + delta, title, now),
        )


# 仅演示进程用内置先修边，正式环境仍从课程图谱读取。
def demo_edges(cid):
    name = db.get_course(cid)["course_name"]
    pairs = [(3, 1), (3, 2), (2, 4), (4, 5)] if name == "数据结构与算法" else [(1, 2)] if name in topics else []
    return [{"src": f"kp{x}", "dst": f"kp{y}"} for x, y in pairs]


app.dependency_overrides[edge_provider] = lambda: demo_edges
print("独立演示库", root / "demo.db")
if __name__ == "__main__" and "--seed-only" not in sys.argv:
    print("http://127.0.0.1:18735  demo_teacher / demo_student  密码 demo123456")
    uvicorn.run(app, host="127.0.0.1", port=18735, log_level="error")
