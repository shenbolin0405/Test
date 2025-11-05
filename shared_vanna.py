# shared_vanna.py
import os

from appUtils.database_manager import DatabaseManager

os.environ['HF_ENDPOINT'] = 'https://hf-mirror.com'
import streamlit as st
from langchain_community.vectorstores import Chroma
from vanna.chromadb import ChromaDB_VectorStore
from vanna.deepseek import DeepSeekChat
from langchain_huggingface import HuggingFaceEmbeddings

from appUtils.sql_clean import clean_generated_sql
from build_detailed_schema_kb import EMBEDDING_MODEL_NAME, VECTOR_DB_PATH

EMBEDDING_MODEL_NAME = "BAAI/bge-large-zh-v1.5"
VECTOR_DB_PATH = "./schema_vectordb_detailed"
DEEPSEEK_API_KEY = st.secrets.get("DEEPSEEK_API_KEY")


@st.cache_data
def load_column_comment_map(_vn):  # 传入_vn实例以复用其数据库连接
    """
    从数据库加载所有表的“字段名-注释”映射，并缓存结果。
    返回一个形如 {'table_name.column_name': '中文注释', ...} 的字典。
    """
    print("--- 正在加载并缓存列名注释映射... ---")

    db_name = st.secrets.get("MYSQL_DATABASE")
    df_tables = _vn.run_sql(f"SELECT table_name FROM information_schema.tables WHERE table_schema = '{db_name}'")

    if df_tables is None or df_tables.empty:
        return {}

    df_tables.columns = [col.lower() for col in df_tables.columns]
    table_names = df_tables['table_name'].tolist()

    full_map = {}
    for table_name in table_names:
        df_columns = _vn.run_sql(
            f"""
            SELECT COLUMN_NAME, COLUMN_COMMENT 
            FROM information_schema.columns 
            WHERE table_schema = '{db_name}' AND table_name = '{table_name}'
            """
        )
        if df_columns is not None and not df_columns.empty:
            for index, row in df_columns.iterrows():
                if row['COLUMN_COMMENT'] and row['COLUMN_COMMENT'].strip():
                    key = f"{table_name}.{row['COLUMN_NAME']}"
                    full_map[key] = row['COLUMN_COMMENT']

    print(f"✅ 列名注释映射加载并缓存成功！共加载 {len(full_map)} 条注释。")
    return full_map


@st.cache_resource
def setup_vanna():
    """
    初始化并配置Vanna实例。
    """
    DEEPSEEK_API_KEY = st.secrets.get("DEEPSEEK_API_KEY")
    MYSQL_HOST = st.secrets.get("MYSQL_HOST")
    MYSQL_PORT = st.secrets.get("MYSQL_PORT")
    MYSQL_USER = st.secrets.get("MYSQL_USER")
    MYSQL_PASSWORD = st.secrets.get("MYSQL_PASSWORD")
    MYSQL_DATABASE = st.secrets.get("MYSQL_DATABASE")

    # ==============================================================================
    #  2. (核心) 创建一个符合 ChromaDB 最新规范的嵌入函数类
    # ==============================================================================
    from chromadb import EmbeddingFunction, Documents, Embeddings

    class BGE_EmbeddingFunction(EmbeddingFunction):
        def __init__(self, hf_embeddings_model):
            self._model = hf_embeddings_model

        # ChromaDB 的核心要求是实现 __call__ 方法
        def __call__(self, input: Documents) -> Embeddings:
            # 将调用直接转发给我们持有的 Hugging Face 模型
            return self._model.embed_documents(input)

    # ==============================================================================

    class MyVanna(ChromaDB_VectorStore, DeepSeekChat):
        def __init__(self, config=None):
            try:
                self.db_manager = DatabaseManager()
                print("INFO: DatabaseManager initialized within MyVanna.")
            except Exception as e:
                raise RuntimeError(f"在 MyVanna 初始化时，无法创建 DatabaseManager 实例: {e}")
            # 1. 从缓存中获取 BGE 模型
            hf_embeddings_model = get_cached_embedding_model()

            # 2. 创建一个符合 ChromaDB 规范的嵌入函数实例
            chroma_embedding_function = BGE_EmbeddingFunction(hf_embeddings_model)

            # 3. 初始化 ChromaDB_VectorStore，传入我们新的、兼容的嵌入函数
            ChromaDB_VectorStore.__init__(self, config={
                'path': './chroma_db',
                'embedding_function': chroma_embedding_function
            })

            # 4. 初始化 DeepSeekChat
            DeepSeekChat.__init__(self, config={
                'api_key': DEEPSEEK_API_KEY,
                'model': 'deepseek-chat'
            })

            # 5. 加载精细化的表结构知识库
            try:
                # LangChain 的 Chroma 可以直接使用原始的 HuggingFaceEmbeddings 对象
                self.schema_vectorstore = Chroma(
                    persist_directory=VECTOR_DB_PATH,
                    embedding_function=hf_embeddings_model
                )
                self.schema_retriever = self.schema_vectorstore.as_retriever(search_kwargs={"k": 10})
                print("INFO: 精细化表结构知识库已成功加载。")
            except Exception as e:
                print(f"错误：加载表结构知识库失败！请先运行 build_detailed_schema_kb.py。错误: {e}")
                self.schema_retriever = None

        def get_related_ddl(self, question: str, **kwargs) -> list[str]:
            """
            重写此方法，使用精细化的向量知识库来动态检索最相关的 DDL。
            """
            if not self.schema_retriever:
                return []  # 如果知识库加载失败，返回空列表

            # 1. 使用检索器，根据用户问题找出最相似的“微文档”
            print(f"INFO: 正在为问题 '{question}' 检索相关表...")
            retrieved_docs = self.schema_retriever.invoke(question)

            # 2. 从检索到的文档的 metadata 中，提取出所有不重复的表名
            relevant_table_names = set()
            for doc in retrieved_docs:
                if "table_name" in doc.metadata:
                    relevant_table_names.add(doc.metadata["table_name"])

            if not relevant_table_names:
                print("警告：未能根据问题检索到任何相关的数据表。")
                return []

            print(f"INFO: 检索到的相关表: {list(relevant_table_names)}")

            # 3. 只为这些高度相关的表，去数据库实时查询完整的 DDL
            final_ddls = []
            for table_name in relevant_table_names:
                try:
                    # --- 核心修改：直接使用 self.db_manager.query ---
                    # 1. 调用 query 方法
                    ddl_result = self.db_manager.query(f"SHOW CREATE TABLE `{table_name}`")

                    # 2. 检查返回的字典，并提取数据
                    if ddl_result["success"] and ddl_result["data"]:
                        # db_manager.query 返回的是字典列表，所以我们取第一个字典
                        # 'Create Table' 是 SHOW CREATE TABLE 返回的列名
                        ddl_string = ddl_result["data"][0]['Create Table']
                        final_ddls.append(ddl_string)
                    else:
                        # 如果查询失败，打印错误信息
                        error_msg = ddl_result.get("message", "未知错误")
                        print(f"警告：查询表 '{table_name}' 的 DDL 时，数据库返回错误: {error_msg}")

                except Exception as e:
                    print(f"警告：处理表 '{table_name}' 的 DDL 时发生程序错误: {e}")
                    continue

            print(f"INFO: 成功获取了 {len(final_ddls)} 个相关表的 DDL。")
            return final_ddls

        def generate_sql(self, question: str, **kwargs) -> str:
            """
            重写父类的 generate_sql 方法，使用我们自己定制的 Prompt Template。
            """
            # --- 步骤 1: 像父类一样，先执行信息检索 ---
            # 我们可以直接调用父类提供好的检索方法
            ddl_list = self.get_related_ddl(question, **kwargs)
            doc_list = self.get_related_documentation(question, **kwargs)
            sql_list = self.get_similar_question_sql(question, **kwargs)

            # --- 步骤 2: 将检索到的信息格式化成字符串 ---
            # 这里的格式化逻辑可以根据您的需要进行调整
            ddl_str = "\n\n".join(ddl_list)
            doc_str = "\n\n".join(doc_list)

            # 将 SQL 范例格式化得更清晰
            sql_examples_str = "\n---\n".join([
                f"/* 用户问题: {item['question']} */\n{item['sql']}" for item in sql_list
            ])

            # --- 步骤 3: 定义您自己的、优化后的 Prompt Template ---
            # 这是您可以尽情发挥创造力的地方！

            # 优化点 1: 给予更明确的角色和任务
            system_prompt = f"""
                你是一位顶级的中国联通(Unicom)数据分析师和MySQL 8专家。你的唯一任务是根据用户的自然语言问题，生成精确、高效、且符合中国联通业务逻辑的MySQL 8查询语句。

                **你的任务:**
                根据下面提供的“核心业务逻辑”、“数据库结构”、“补充业务术语”和“SQL查询范例”，以及用户的“当前问题”，生成一段可以在MySQL中直接执行的SQL代码。

                **严格遵守以下规则:**
                1.  **只返回SQL代码**: 你的回答必须是纯粹的SQL查询，不包含任何解释、Markdown标记（如```sql）、注释（如--）或其他任何文字。
                2.  **使用反引号**: 所有的表名和字段名都必须用反引号 `` ` `` 包裹。例如：`SELECT * FROM `t_asset_detail` WHERE `asset_name` = 'value';`
                3.  **精准匹配**: 生成的SQL必须严格对应提供的“数据库结构”，严禁捏造不存在的字段或表。
                4.  **字符串匹配**:
                    * 当用户查询名称、描述、型号等文本字段时，默认使用 `LIKE '%用户输入%'` 进行模糊匹配。
                    * 当用户查询“编号”、“ID”、“ESN码”或“IP地址”时，优先使用 `=` 进行精确匹配。
                5.  **学习范例**: “SQL查询范例”是你学习如何处理类似问题的最佳参考。
                6.  **理解术语**: 参考“补充业务术语”中的信息。
                ---


            ---
            ### 上下文信息 (由Vanna动态检索) ###
            **1. 数据库结构 (DDL):**
            {ddl_str}
        
            **2. 业务术语解释 (Documentation):**
            {doc_str}
        
            **3. SQL查询范例 (SQL Examples):**
            {sql_examples_str}
            ---
            """
            # 优化点 2: 用户问题被清晰地标识出来
            user_prompt = f"**当前问题:**\n\"{question}\""

            # --- 步骤 4: 构建 Prompt 并调用底层的 submit_prompt 方法 ---
            # Vanna 的 LLM 类都有一个 submit_prompt 方法，我们直接调用它
            # 我们需要将字符串 Prompt 包装成 Vanna 的消息格式
            prompt_messages = [
                self.system_message(system_prompt),
                self.user_message(user_prompt)
            ]

            # 调用 DeepSeekChat 父类中的 submit_prompt 方法
            generated_sql = self.submit_prompt(prompt_messages, **kwargs)

            # --- 步骤 5: (可选但推荐) 对返回的 SQL 进行后处理 ---
            clean_sql = clean_generated_sql(generated_sql)

            print("--- Custom Prompt Used ---")
            print(f"Final Cleaned SQL: {clean_sql}")

            return clean_sql


    vn = MyVanna()
    vn.connect_to_mysql(
        host=MYSQL_HOST,
        user=MYSQL_USER,
        password=MYSQL_PASSWORD,
        dbname=MYSQL_DATABASE,
        port=MYSQL_PORT
    )
    # 在实例创建后，立刻加载列名映射
    column_map = load_column_comment_map(vn)

    print("--- ✅ 初始化成功！---")
    return vn, column_map


def get_vanna():
    """
    这是所有页面调用的入口函数。
    """
    return setup_vanna()


@st.cache_resource
def get_cached_embedding_model():
    """
    加载并全局缓存 BGE 嵌入模型实例。
    这个函数在整个 Streamlit 服务生命周期中只会被执行一次。
    """
    print("--- (执行一次) 正在加载 BGE 嵌入模型到全局缓存... ---")

    model_kwargs = {'device': 'cpu'}
    encode_kwargs = {'normalize_embeddings': True}

    # 返回原始的 HuggingFaceEmbeddings 实例
    embeddings = HuggingFaceEmbeddings(
        model_name=EMBEDDING_MODEL_NAME,
        model_kwargs=model_kwargs,
        encode_kwargs=encode_kwargs
    )

    print("--- (执行一次) BGE 嵌入模型已成功加载。 ---")
    return embeddings