# build_detailed_schema_kb.py
import os
import shutil

os.environ['HF_ENDPOINT'] = 'https://hf-mirror.com'
from langchain_community.vectorstores import Chroma
from langchain_huggingface import HuggingFaceEmbeddings
from langchain_core.documents import Document
from appUtils.database_manager import DatabaseManager  # 确保可以导入
from appUtils.field import get_db_manager

# --- 配置 ---
# 使用一个好的中文嵌入模型
EMBEDDING_MODEL_NAME = "BAAI/bge-large-zh-v1.5"
# 向量数据库的持久化存储路径
VECTOR_DB_PATH = "./schema_vectordb_detailed"


def create_finely_tuned_schema_knowledge_base():
    """
    遍历数据库，为每个表的每个字段创建独立的“微文档”，
    并将其向量化后存入 ChromaDB。
    """
    print("--- 开始构建精细化表结构知识库 ---")

    try:
        db_manager = DatabaseManager()
        database_name = db_manager.database
    except Exception as e:
        print(f"错误：无法初始化数据库连接。{e}")
        return

    query_tables = """
                   SELECT table_name
                   FROM information_schema.tables
                   WHERE table_schema = %s \
                     AND (table_name LIKE 't_%%' OR table_name LIKE 'ai_t_%%') \
                   """
    # 我们需要将数据库名作为参数传递，以提高安全性和准确性
    params = (db_manager.database,)

    result_tables = db_manager.query(query_tables, params)

    if not (result_tables["success"] and result_tables["data"]):
        print("错误：无法从数据库获取表列表。")
        # 打印详细错误以供调试
        if "message" in result_tables:
            print(f"数据库错误: {result_tables['message']}")
        return
    table_names = [list(row.values())[0] for row in result_tables["data"]]
    print(f"发现 {len(table_names)} 个业务表，准备处理...")

    # 2. 遍历所有表，为每个字段创建“微文档”
    all_chunks = []
    for table_name in table_names:
        # 获取该表所有字段的详细信息（名称、类型、注释）
        query_columns = """
                        SELECT COLUMN_NAME, COLUMN_TYPE, COLUMN_COMMENT
                        FROM INFORMATION_SCHEMA.COLUMNS
                        WHERE TABLE_SCHEMA = %s \
                          AND TABLE_NAME = %s
                        ORDER BY ORDINAL_POSITION \
                        """
        params = (database_name, table_name)
        result_columns = db_manager.query(query_columns, params)

        if not (result_columns["success"] and result_columns["data"]):
            print(f"警告：无法获取表 '{table_name}' 的字段信息，已跳过。")
            continue

        # 为每个字段创建一个 LangChain Document 对象
        for column_info in result_columns["data"]:
            field_name = column_info['COLUMN_NAME']
            field_type = column_info['COLUMN_TYPE']
            field_comment = column_info['COLUMN_COMMENT'] or "无"

            # 创建对语义搜索友好的文本块 (chunk)
            content = (
                f"表 '{table_name}' 中包含一个名为 '{field_name}' 的字段。"
                f"它的业务含义是 '{field_comment}'，数据类型为 '{field_type}'。"
            )

            # 创建 Document 对象，并将 table_name 存入 metadata
            # 这在后续检索时至关重要！
            doc = Document(
                page_content=content,
                metadata={"table_name": table_name}
            )
            all_chunks.append(doc)

    if not all_chunks:
        print("错误：未能为任何字段创建文档块。")
        return

    print(f"成功为 {len(all_chunks)} 个字段创建了文档块。")

    # 3. 初始化嵌入模型
    print(f"正在加载嵌入模型: {EMBEDDING_MODEL_NAME}...")
    model_kwargs = {'device': 'cpu'}
    encode_kwargs = {'normalize_embeddings': True}
    embeddings = HuggingFaceEmbeddings(
        model_name=EMBEDDING_MODEL_NAME,
        model_kwargs=model_kwargs,
        encode_kwargs=encode_kwargs
    )

    # 4. 创建并持久化向量数据库
    print(f"正在将文档块向量化并存入 '{VECTOR_DB_PATH}'...")
    Chroma.from_documents(
        documents=all_chunks,
        embedding=embeddings,
        persist_directory=VECTOR_DB_PATH
    )

    print("✅ 精细化表结构知识库已成功创建！")


if __name__ == "__main__":
    create_finely_tuned_schema_knowledge_base()