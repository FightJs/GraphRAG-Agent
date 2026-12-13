import json, uuid
from pathlib import Path
from datetime import datetime
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from app.config import settings
from app.models.db_models import Document

def _kg_path(doc_id: str) -> Path:
    return Path(settings.KG_DIR) / f"{doc_id}.json"

async def get_kg(db: AsyncSession, doc_id: str, owner_id: str) -> dict:
    result = await db.execute(select(Document).where(Document.doc_id == doc_id, Document.owner_id == owner_id))
    doc = result.scalar_one_or_none()
    if not doc:
        raise ValueError("4041:文档不存在")
    if doc.status != "indexed":
        raise ValueError("4043:文档尚未完成索引")
    kp = _kg_path(doc_id)
    if not kp.exists():
        raise ValueError("4043:KG数据不存在")
    return json.loads(kp.read_text(encoding="utf-8"))

def _require_str(value, field: str, op: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"4222:{op} 缺少有效 {field}")
    return value


def _require_dict(value, field: str, op: str) -> dict:
    if not isinstance(value, dict):
        raise ValueError(f"4222:{op} 缺少有效 {field}")
    return value


async def apply_kg_operations(db: AsyncSession, doc_id: str, owner_id: str, operations: list[dict]) -> dict:
    result = await db.execute(select(Document).where(Document.doc_id == doc_id, Document.owner_id == owner_id))
    doc = result.scalar_one_or_none()
    if not doc:
        raise ValueError("4041:文档不存在")
    if doc.status != "indexed":
        raise ValueError("4031:无权限编辑该文档的知识图谱")
    kp = _kg_path(doc_id)
    if not kp.exists():
        raise ValueError("4043:KG数据不存在")
    kg = json.loads(kp.read_text(encoding="utf-8"))
    nodes = {n["id"]: n for n in kg["nodes"]}
    edges = {e["id"]: e for e in kg["edges"]}
    applied = 0
    skipped = 0
    VALID_OPS = {"add_node","update_node","delete_node","add_edge","update_edge","delete_edge"}
    for op_data in operations:
        op = op_data.get("op")
        if op not in VALID_OPS:
            raise ValueError(f"4222:op字段值非法，应为 {'/'.join(VALID_OPS)}")
        if op == "add_node":
            node = dict(_require_dict(op_data.get("node"), "node", op))
            nid = _require_str(node.get("id"), "node.id", op)
            if nid in nodes:
                skipped += 1
            else:
                nodes[nid] = node
                applied += 1
        elif op == "update_node":
            nid = _require_str(op_data.get("node_id"), "node_id", op)
            patch = _require_dict(op_data.get("patch"), "patch", op)
            if nid not in nodes:
                skipped += 1
            else:
                nodes[nid].update({k: v for k, v in patch.items() if k != "id"})
                applied += 1
        elif op == "delete_node":
            nid = _require_str(op_data.get("node_id"), "node_id", op)
            if nid in nodes:
                del nodes[nid]
                edges = {eid: e for eid, e in edges.items() if e["source"] != nid and e["target"] != nid}
                applied += 1
            else:
                skipped += 1
        elif op == "add_edge":
            edge = dict(_require_dict(op_data.get("edge"), "edge", op))
            _require_str(edge.get("source"), "edge.source", op)
            _require_str(edge.get("target"), "edge.target", op)
            eid = edge.get("id") or str(uuid.uuid4())
            edge["id"] = eid
            if eid in edges:
                skipped += 1
            else:
                edges[eid] = edge
                applied += 1
        elif op == "update_edge":
            eid = _require_str(op_data.get("edge_id"), "edge_id", op)
            patch = _require_dict(op_data.get("patch"), "patch", op)
            if eid not in edges:
                skipped += 1
            else:
                edges[eid].update({k: v for k, v in patch.items() if k != "id"})
                applied += 1
        elif op == "delete_edge":
            eid = _require_str(op_data.get("edge_id"), "edge_id", op)
            if eid in edges:
                del edges[eid]
                applied += 1
            else:
                skipped += 1
    kg["nodes"] = list(nodes.values())
    kg["edges"] = list(edges.values())
    now = datetime.utcnow().isoformat() + "Z"
    kg["meta"] = {"total_nodes": len(kg["nodes"]), "total_edges": len(kg["edges"]), "last_edited_at": now}
    kp.write_text(json.dumps(kg, ensure_ascii=False, indent=2))
    doc.node_count = len(kg["nodes"])
    doc.edge_count = len(kg["edges"])
    doc.kg_edited_at = datetime.utcnow()
    await db.commit()
    return {"doc_id": doc_id, "applied_ops": applied, "skipped_ops": skipped, "meta": kg["meta"]}
