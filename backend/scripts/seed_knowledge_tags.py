"""Seed / sync the course knowledge tag tree (idempotent, preserves question links)."""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import select

from app.db import SessionLocal
from app.question_models import QuestionTag, Tag
from app.question_routes import set_tag_path, sync_descendant_paths

# 课程知识体系主模块。
SEED_TREE = [
    (
        "C语言",
        [
            ("基础语法", [("数据类型", []), ("运算符", []), ("流程控制", [])]),
            ("数组", [("一维数组", []), ("二维数组", []), ("字符数组", [])]),
            ("指针", [("指针基础", []), ("指针与数组", []), ("函数指针", [])]),
            ("结构体", []),
        ],
    ),
    (
        "Linux",
        [
            ("Linux基础", []),
            ("Shell与工具", []),
        ],
    ),
    (
        "数据结构",
        [
            ("线性表", []),
            ("栈与队列", []),
            ("树与图", []),
            ("排序与查找", []),
        ],
    ),
    (
        "交叉开发",
        [
            ("交叉编译", []),
            ("嵌入式Linux", []),
            ("烧录与调试", []),
        ],
    ),
    (
        "文件IO",
        [
            ("标准IO", []),
            ("系统调用IO", []),
            ("目录与文件属性", []),
        ],
    ),
    (
        "并发",
        [
            ("多进程", []),
            ("多线程", []),
            ("同步与互斥", []),
        ],
    ),
    (
        "网络编程",
        [
            ("TCP/UDP", []),
            ("Socket编程", []),
            ("并发网络服务", []),
        ],
    ),
    (
        "C++",
        [
            ("面向对象", []),
            ("STL", []),
            ("多线程", []),
        ],
    ),
    (
        "STM32",
        [
            ("GPIO与中断", []),
            ("定时器", []),
            ("串口通信", []),
            ("外设驱动", []),
        ],
    ),
]

ROOT_NAMES = {name for name, _ in SEED_TREE}

# 在 seed 之前执行：把旧节点提升/改名到目标位置（目标同名节点不存在时才搬）。
# (old_full_path, new_parent_full_path|None, new_name)
RELOCATIONS = [
    ("Linux / 文件IO", None, "文件IO"),
    ("Linux / 网络编程", None, "网络编程"),
    ("Linux / 进程与线程", None, "并发"),
]

# 题目关联从旧路径迁到新路径（seed 之后）。
REMAP_PATHS = {
    "Python3": "C语言",
    "Python3 / 子级": "C语言",
    "Linux / 驱动开发": "交叉开发",
    "嵌入式": "STM32",
    "嵌入式 / ARM开发": "STM32 / GPIO与中断",
    "嵌入式 / LCD显示": "STM32 / 外设驱动",
    "嵌入式 / 串口通信": "STM32 / 串口通信",
    "嵌入式 / 交叉编译": "交叉开发 / 交叉编译",
}


def find_sibling(db, name: str, parent: Tag | None) -> Tag | None:
    stmt = select(Tag).where(Tag.name == name)
    if parent is None:
        stmt = stmt.where(Tag.parent_id.is_(None))
    else:
        stmt = stmt.where(Tag.parent_id == parent.id)
    return db.scalar(stmt)


def find_by_path(db, full_path: str | None) -> Tag | None:
    if not full_path:
        return None
    return db.scalar(select(Tag).where(Tag.full_path == full_path).limit(1))


def upsert_node(db, name: str, parent: Tag | None, sort_order: int) -> Tag:
    existing = find_sibling(db, name, parent)
    if existing:
        set_tag_path(existing, parent)
        existing.sort_order = sort_order
        existing.is_active = True
        existing.category = "knowledge"
        db.flush()
        sync_descendant_paths(db, existing.id)
        return existing
    tag = Tag(name=name, category="knowledge", sort_order=sort_order, is_active=True)
    set_tag_path(tag, parent)
    db.add(tag)
    db.flush()
    return tag


def seed_branch(db, nodes, parent: Tag | None = None) -> int:
    created_or_updated = 0
    for index, (name, children) in enumerate(nodes):
        tag = upsert_node(db, name, parent, index)
        created_or_updated += 1
        created_or_updated += seed_branch(db, children, tag)
    return created_or_updated


def apply_relocations(db) -> int:
    moved = 0
    for old_path, new_parent_path, new_name in RELOCATIONS:
        tag = find_by_path(db, old_path)
        if tag is None:
            continue
        parent = find_by_path(db, new_parent_path) if new_parent_path else None
        if new_parent_path and parent is None:
            continue
        conflict = find_sibling(db, new_name, parent)
        if conflict is not None and conflict.id != tag.id:
            continue
        tag.name = new_name
        set_tag_path(tag, parent)
        tag.is_active = True
        tag.category = "knowledge"
        db.flush()
        sync_descendant_paths(db, tag.id)
        moved += 1
    return moved


def remap_question_tags(db) -> int:
    moved = 0
    for old_path, new_path in REMAP_PATHS.items():
        old_tag = find_by_path(db, old_path)
        new_tag = find_by_path(db, new_path)
        if old_tag is None or new_tag is None or old_tag.id == new_tag.id:
            continue
        links = db.scalars(select(QuestionTag).where(QuestionTag.tag_id == old_tag.id)).all()
        for link in links:
            exists = db.scalar(
                select(QuestionTag).where(
                    QuestionTag.question_id == link.question_id,
                    QuestionTag.tag_id == new_tag.id,
                )
            )
            if exists is None:
                db.add(QuestionTag(question_id=link.question_id, tag_id=new_tag.id))
                moved += 1
            db.delete(link)
    db.flush()
    return moved


def collect_seed_paths(nodes, parent_path: str | None = None) -> set[str]:
    paths: set[str] = set()
    for name, children in nodes:
        path = name if parent_path is None else f"{parent_path} / {name}"
        paths.add(path)
        paths |= collect_seed_paths(children, path)
    return paths


def deactivate_obsolete(db, keep_paths: set[str]) -> int:
    deactivated = 0
    for tag in db.scalars(select(Tag)).all():
        path = tag.full_path or tag.name
        if path in keep_paths:
            continue
        if tag.is_active:
            tag.is_active = False
            deactivated += 1
    db.flush()
    return deactivated


def main() -> None:
    keep_paths = collect_seed_paths(SEED_TREE)
    with SessionLocal() as db:
        relocated = apply_relocations(db)
        count = seed_branch(db, SEED_TREE)
        remapped = remap_question_tags(db)
        deactivated = deactivate_obsolete(db, keep_paths)
        db.commit()
        print(f"Relocated legacy tags: {relocated}")
        print(f"Seeded/updated {count} knowledge tags")
        print(f"Remapped question-tag links: {remapped}")
        print(f"Deactivated obsolete tags: {deactivated}")


if __name__ == "__main__":
    main()
