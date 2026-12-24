"""文档级知识融合与实体消歧（抽取后的独立后处理层）。

设计边界（务必先读）：

- **V1.1 抽取器冻结**：本包**不修改** `services/knowledge_extractor.py` 的任何逻辑、
  Prompt、实体类别、关系类型与阈值；只导入复用它的 `_normalize_entity_name`。
- **Neo4j 全程只读**。文档内映射保存在关系库 t_kp_fusion_* 中，由 get_graph_v1 折叠。
- 同课程跨文档审核单独存入 t_cross_fusion，按两份文档的 ID 对隔离。
  决定仅用于双文档联合视图，不改变单文档图谱、检索索引或学习记录。
"""
