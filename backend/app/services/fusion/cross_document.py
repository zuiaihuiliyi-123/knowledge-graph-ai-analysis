"""同课程双文档只读融合。输入为已应用各自文档内映射的图，输出不写回。"""
import re
from collections import defaultdict
from copy import deepcopy

from .entity_normalizer import gloss_pairs, normalize
from .graph_folder import fold_graph


def _keys(node):
    name = node["label"]
    primary = normalize(name)
    keys = {primary}
    # 只接受本名参与的等价式，忽略描述中提到的其他术语。
    for text in (name, (node.get("description") or "")[:160]):
        for a, b in gloss_pairs(text):
            pair = {normalize(a), normalize(b)}
            if primary in pair or (text == name and name.endswith(("）", ")"))):
                keys.update(pair)
    return keys - {""}


def _grams(node):
    text = re.sub(r"[^\w+#]", "", (node.get("description") or "")[:600].casefold())
    return {text[i:i+2] for i in range(len(text) - 1)}


def _neighbors(graph):
    labels = {n["id"]: normalize(n["label"]) for n in graph["nodes"]}
    result = defaultdict(set)
    for e in graph["edges"]:
        a, b = e["source"], e["target"]
        result[a].add(("out", e["type"], labels[b]))
        result[b].add(("in", e["type"], labels[a]))
    return result


def preview(left, right, left_id, right_id):
    nodes, edges = [], []
    index = defaultdict(list)
    for graph, did in ((left, left_id), (right, right_id)):
        for n in graph["nodes"]:
            node = deepcopy(n)
            node["properties"]["document_id"] = did
            nodes.append(node)
            if did == left_id:
                for key in _keys(n):
                    index[key].append(n["id"])
        edges.extend(graph["edges"])
    lookup = {n["id"]: n for n in nodes}
    if len(lookup) != len(nodes):
        raise ValueError("知识点标识重复，无法安全对齐")
    near_a, near_b = _neighbors(left), _neighbors(right)
    pairs, counts = [], defaultdict(int)
    for b in right["nodes"]:
        matches = {kid for key in _keys(b) for kid in index[key]}
        for kid in sorted(matches):
            pairs.append((kid, b["id"]))
            counts[kid] += 1
            counts[b["id"]] += 1

    mapping, decisions = {}, []
    partial = bool(left.get("truncated") or right.get("truncated"))
    for aid, bid in pairs:
        a, b = lookup[aid], lookup[bid]
        x, y = _grams(a), _grams(b)
        overlap = len(x & y)
        similarity = overlap / max(1, len(x | y))
        common = len(near_a[aid] & near_b[bid])
        ca, cb = a["properties"].get("category"), b["properties"].get("category")
        if partial:
            reason = "图谱不完整"
        elif counts[aid] > 1 or counts[bid] > 1:
            reason = "存在多义候选"
        elif normalize(a["label"]) not in _keys(b) and normalize(b["label"]) not in _keys(a):
            reason = "仅共享别名"
        elif not ca or ca != cb:
            reason = "类别冲突或缺失"
        elif a["properties"].get("is_manual") or b["properties"].get("is_manual"):
            reason = "保护人工节点"
        elif overlap >= 4 and (similarity >= 0.55 or (common and similarity >= 0.3)):
            mapping[bid] = aid
            reason = "同名" if normalize(a["label"]) == normalize(b["label"]) else "显式别名"
        else:
            reason = "上下文证据不足"
        decisions.append({"left": a["label"], "right": b["label"], "left_id": aid, "right_id": bid,
                          "merged": bid in mapping, "reason": reason,
                          "similarity": round(similarity * 100), "common": common})
    folded, links = fold_graph(nodes, edges, mapping)
    for n in folded:
        for source in n["properties"].get("fused_from", []):
            if source["kp_id"] in mapping:
                source["document_id"] = right_id
    return {"nodes": folded, "edges": links, "decisions": decisions, "merged": len(mapping),
            "truncated": partial, "total_nodes": left["total_nodes"] + right["total_nodes"]}
