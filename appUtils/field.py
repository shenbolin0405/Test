"""
    这部分为自定义字段所需要的数据库查询工具
"""
from typing import Union, List

import streamlit as st

from appUtils.session_manager import get_session_value, set_session_value


# ------------------------------
# 数据库连接函数
# ------------------------------
def get_db_manager():
    """获取数据库管理器实例"""
    return st.session_state.get('db_manager')

def get_foreign_keys(db_manager, database_name):
    """获取数据库的外键关系信息"""
    try:
        query = """
        SELECT 
            TABLE_NAME, 
            COLUMN_NAME, 
            REFERENCED_TABLE_NAME, 
            REFERENCED_COLUMN_NAME
        FROM INFORMATION_SCHEMA.KEY_COLUMN_USAGE 
        WHERE TABLE_SCHEMA = %s 
        AND REFERENCED_TABLE_NAME IS NOT NULL
        ORDER BY TABLE_NAME, COLUMN_NAME
        """

        result = db_manager.query(query, (database_name,))
        if not result['success']:
            return {}

        foreign_keys = {}
        for row in result['data']:
            table_name = row['TABLE_NAME']
            column_name = row['COLUMN_NAME']
            ref_table = row['REFERENCED_TABLE_NAME']
            ref_column = row['REFERENCED_COLUMN_NAME']

            if table_name not in foreign_keys:
                foreign_keys[table_name] = []

            foreign_keys[table_name].append({
                'column': column_name,
                'referenced_table': ref_table,
                'referenced_column': ref_column
            })

        return foreign_keys
    except Exception as e:
        print(f"获取外键信息失败: {str(e)}")
        return {}


def get_table_structure():
    """获取数据库表结构信息，格式化为适合LLM使用的格式"""
    db_manager = get_session_value('db_manager')
    if not db_manager:
        st.error("数据库管理器未初始化")
        return ""

    try:
        # 获取所有表名
        tables_result = db_manager.query("SHOW TABLES")
        if not tables_result['success']:
            return ""

        tables = [list(row.values())[0] for row in tables_result['data']]

        # 构建详细的表结构信息
        table_info = "数据库表结构信息:\n\n"

        for table in tables:
            # 获取表注释
            table_comment_result = db_manager.query(f"""
                SELECT TABLE_COMMENT 
                FROM INFORMATION_SCHEMA.TABLES 
                WHERE TABLE_SCHEMA = '{db_manager.database}' 
                AND TABLE_NAME = '{table}'
            """)

            table_comment = ""
            if table_comment_result['success'] and table_comment_result['data']:
                table_comment = table_comment_result['data'][0]['TABLE_COMMENT'] or "无注释"

            # 获取详细的列信息
            columns_result = db_manager.query(f"""
                SELECT 
                    COLUMN_NAME, 
                    COLUMN_TYPE, 
                    IS_NULLABLE, 
                    COLUMN_KEY, 
                    COLUMN_DEFAULT, 
                    EXTRA,
                    COLUMN_COMMENT
                FROM INFORMATION_SCHEMA.COLUMNS 
                WHERE TABLE_SCHEMA = '{db_manager.database}' 
                AND TABLE_NAME = '{table}'
                ORDER BY ORDINAL_POSITION
            """)

            table_info += f"表名: {table} (注释: {table_comment})\n"

            if columns_result['success'] and columns_result['data']:
                table_info += "列信息:\n"
                for col in columns_result['data']:
                    col_name = col['COLUMN_NAME']
                    col_type = col['COLUMN_TYPE']
                    is_nullable = col['IS_NULLABLE']
                    col_key = col['COLUMN_KEY']
                    col_default = col['COLUMN_DEFAULT'] or "NULL"
                    extra = col['EXTRA']
                    col_comment = col['COLUMN_COMMENT'] or "无注释"

                    # 格式化列信息
                    table_info += f"  - {col_name}: {col_type} "
                    if col_key == 'PRI':
                        table_info += "(主键) "
                    elif col_key == 'UNI':
                        table_info += "(唯一) "
                    elif col_key == 'MUL':
                        table_info += "(索引) "

                    table_info += f"[{is_nullable}] "

                    if extra:
                        table_info += f"({extra}) "

                    table_info += f"默认值: {col_default} "
                    table_info += f"注释: {col_comment}\n"
            else:
                table_info += "无法获取列信息\n"

            table_info += "\n"  # 表之间的分隔空行

        return table_info

    except Exception as e:
        st.error(f"获取表结构失败: {str(e)}")
        return ""

def initialize_db_info():
    """初始化数据库信息"""
    # 获取表结构信息
    if not get_session_value('table_info'):
        with st.spinner("正在获取数据库表结构..."):
            table_info = get_table_structure()
            set_session_value('table_info', table_info)

    # 获取表注释信息
    if not get_session_value('table_comments'):
        with st.spinner("正在获取表注释信息..."):
            try:
                db_manager = get_session_value('db_manager')
                if db_manager:
                    # 获取所有表的注释
                    query = """
                    SELECT TABLE_NAME, TABLE_COMMENT 
                    FROM INFORMATION_SCHEMA.TABLES 
                    WHERE TABLE_SCHEMA = %s
                    """
                    result = db_manager.query(query, (db_manager.database,))
                    if result['success']:
                        table_comments = {
                            row['TABLE_NAME']: row['TABLE_COMMENT'] or row['TABLE_NAME']
                            for row in result['data']
                        }
                        set_session_value('table_comments', table_comments)
            except Exception as e:
                st.warning(f"获取表注释失败: {str(e)}")

    # 获取外键信息
    if not get_session_value('foreign_keys'):
        with st.spinner("正在获取外键关系信息..."):
            try:
                db_manager = get_session_value('db_manager')
                if db_manager:
                    foreign_keys = get_foreign_keys(db_manager, db_manager.database)
                    set_session_value('foreign_keys', foreign_keys)
            except Exception as e:
                st.warning(f"获取外键信息失败: {str(e)}")

def get_table_information(table_names: Union[str, List[str]], db_manager) -> str:
    """
    获取指定一张或多张表的详细信息，并格式化为对LLM友好的字符串。
    信息包括完整的 CREATE TABLE 语句和每个字段的中文注释。

    Args:
        table_names: 一个包含表名的列表，或者单个表名字符串。
        db_manager: 一个已经实例化的 DatabaseManager 对象。

    Returns:
        一个格式化好的字符串，包含了所有指定表的详细信息。
        如果出错或找不到任何表，则返回一个提示性字符串。
    """
    if not db_manager:
        return "错误：数据库管理器未初始化。"

    if isinstance(table_names, str):
        table_names = [table_names]  # 如果传入的是单个字符串，转为列表

    if not table_names:
        return ""  # 如果列表为空，返回空字符串

    all_tables_info = []
    database_name = db_manager.database

    for table_name in table_names:
        # --- 1. 获取完整的 CREATE TABLE 语句 (DDL) ---
        ddl_result = db_manager.query(f"SHOW CREATE TABLE `{table_name}`")
        if not (ddl_result["success"] and ddl_result["data"]):
            st.warning(f"无法获取表 '{table_name}' 的结构信息。")
            continue

        # DDL 在 'Create Table' 这个键中
        ddl = ddl_result["data"][0]['Create Table']

        # --- 2. 获取该表中所有字段的中文注释 ---
        #    我们直接从 information_schema 查询，效率很高
        comments_sql = """
                       SELECT COLUMN_NAME, COLUMN_COMMENT
                       FROM INFORMATION_SCHEMA.COLUMNS
                       WHERE TABLE_SCHEMA = %s \
                         AND TABLE_NAME = %s \
                       """
        params = (database_name, table_name)
        comments_result = db_manager.query(comments_sql, params)

        field_comments = []
        if comments_result["success"] and comments_result["data"]:
            for row in comments_result["data"]:
                # 只添加有实际注释的字段，避免冗余
                if row['COLUMN_COMMENT']:
                    field_comments.append(f"  - 字段 `{row['COLUMN_NAME']}` 的注释是: {row['COLUMN_COMMENT']}")

        # --- 3. 将所有信息组合成一段对 LLM 友好的文本 ---
        table_info_str = f"--- 表名: `{table_name}` ---\n"
        table_info_str += "表结构 (DDL):\n"
        table_info_str += f"{ddl};\n\n"

        if field_comments:
            table_info_str += "字段注释:\n"
            table_info_str += "\n".join(field_comments)

        all_tables_info.append(table_info_str)

    if not all_tables_info:
        return "错误：未能获取任何指定表的结构信息。"

    return "\n\n".join(all_tables_info)

def get_all_categories():
    """
    获取所有自定义类别

    返回:
        list: 包含所有自定义类别的列表
    """
    db_manager = get_db_manager()
    if not db_manager:
        st.error("数据库管理器未初始化")
        return []

    try:
        query = "SELECT DISTINCT custom_category FROM ai_custom ORDER BY custom_category"
        result = db_manager.query(query)

        if result['success']:
            categories = [row['custom_category'] for row in result['data']]
            return categories
        else:
            st.error(f"查询失败: {result['message']}")
            return []

    except Exception as e:
        st.error(f"查询时发生错误: {str(e)}")
        return []

def get_field_names_by_category(custom_category):
    """
    根据 custom_category 查询 field_name 集合
    参数:
        custom_category (str): 自定义类别名称
    返回:
        list: 包含所有匹配的 field_name 的列表，如果出错则返回空列表
    """
    db_manager = get_db_manager()
    if not db_manager:
        st.error("数据库管理器未初始化")
        return []

    try:
        # 执行查询
        query = "SELECT field_name FROM ai_custom WHERE custom_category = %s"
        result = db_manager.query(query, (custom_category,))

        if result['success']:
            # 提取所有 field_name 并返回
            field_names = [row['field_name'] for row in result['data']]
            return field_names
        else:
            st.error(f"查询失败: {result['message']}")
            return []

    except Exception as e:
        st.error(f"查询时发生错误: {str(e)}")
        return []

def detect_category_in_query(user_input):
    """
    检测用户查询中是否包含自定义类别

    参数:
        user_input (str): 用户输入的自然语言查询

    返回:
        tuple: (检测到的类别, 类别对应的字段列表) 或 (None, [])
    """
    # 获取所有类别
    all_categories = get_all_categories()

    if not all_categories:
        return None, []

    # 检测用户输入中是否包含任何类别
    detected_categories = []
    for category in all_categories:
        if category in user_input:
            detected_categories.append(category)

    # 如果有多个匹配，选择最长的类别（通常更具体）
    if detected_categories:
        # 按长度排序，选择最长的
        detected_categories.sort(key=len, reverse=True)
        selected_category = detected_categories[0]

        # 获取该类别对应的字段
        field_names = get_field_names_by_category(selected_category)

        return selected_category, field_names

    return None, []

def get_table_names_by_category(custom_category):
    """
    根据 custom_category 查询 table_name 集合
    Args:
        custom_category:  自定义类别名称

    Returns:
        list: 包含所有匹配的 table_name 的列表，如果出错则返回空列表
    """
    db_manager = get_db_manager()
    if not db_manager:
        st.error("数据库管理器未初始化")
        return []

    try:
        # 执行查询
        query = "SELECT DISTINCT ai_custom.table_name FROM ai_custom WHERE custom_category = %s"
        result = db_manager.query(query, (custom_category,))

        if result['success']:
            # 提取所有 table_name 并返回
            table_names = [row['table_name'] for row in result['data']]
            return table_names
        else:
            st.error(f"查询失败: {result['message']}")
            return []

    except Exception as e:
        st.error(f"查询时发生错误: {str(e)}")
        return []


def execute_sql_query(sql, params=None):
    """执行SQL查询，用于自定义查询查询表的相关信息"""
    db_manager = get_db_manager()
    if not db_manager:
        return None, "数据库连接未初始化"

    try:
        result = db_manager.query(sql, params)
        if result['success']:
            return result['data'], None
        else:
            return None, result['message']
    except Exception as e:
        return None, f"执行查询错误: {str(e)}"


def execute_sql_update(sql, params=None):
    """执行SQL更新操作"""
    db_manager = get_db_manager()
    if not db_manager:
        return False, "数据库连接未初始化"

    try:
        result = db_manager.update(sql, params)
        if result['success']:
            return True, result.get('message', '操作成功')
        else:
            return False, result['message']
    except Exception as e:
        return False, f"执行更新错误: {str(e)}"

def get_all_tables():
    """获取project数据库中所有数据表名"""
    db_manager = get_db_manager()
    if not db_manager:
        return [], "数据库连接未初始化"

    try:
        # (核心修改) 直接从 INFORMATION_SCHEMA 查询表名和注释
        query = """
                SELECT TABLE_NAME, TABLE_COMMENT
                FROM INFORMATION_SCHEMA.TABLES
                WHERE TABLE_SCHEMA = %s AND TABLE_NAME LIKE 't_%%'
                """
        params = (db_manager.database,)

        result = db_manager.query(query, params)

        if not result['success']:
            return [], result['message']

        # 将结果处理成字典列表
        tables_with_comments = []
        for row in result['data']:
            tables_with_comments.append({
                'table_name': row['TABLE_NAME'],
                # 如果注释为空，则使用表名作为默认注释
                'table_comment': row['TABLE_COMMENT'] or row['TABLE_NAME']
            })

        return tables_with_comments, None

    except Exception as e:
        return [], f"获取表列表及注释错误: {str(e)}"


def get_table_fields_with_comments(table_name):
    """获取指定表的字段名及中文注释"""
    db_manager = get_db_manager()
    if not db_manager:
        return [], "数据库连接未初始化"

    try:
        # 获取当前数据库名
        database = db_manager.database

        result = db_manager.query(f"""
            SELECT COLUMN_NAME, COLUMN_COMMENT 
            FROM INFORMATION_SCHEMA.COLUMNS 
            WHERE TABLE_SCHEMA = '{database}' 
              AND TABLE_NAME = '{table_name}'
            ORDER BY ORDINAL_POSITION
        """)

        if not result['success']:
            return [], result['message']

        fields = []
        for row in result['data']:
            field_name = row['COLUMN_NAME']
            comment = row['COLUMN_COMMENT'] if row['COLUMN_COMMENT'] else field_name
            fields.append((field_name, comment))

        return fields, None
    except Exception as e:
        return [], f"获取字段及注释错误: {str(e)}"


def check_custom_table_exists():
    """检查并创建custom表（含必要字段）"""
    db_manager = get_db_manager()
    if not db_manager:
        return False, "数据库连接未初始化"

    try:
        # 检查表是否存在
        result = db_manager.query("SHOW TABLES LIKE 'ai_custom'")
        if not result['success']:
            return False, result['message']

        if not result['data']:
            # 创建新表
            create_result = db_manager.update("""
                CREATE TABLE `ai_custom`
                (
                    `id`              INT AUTO_INCREMENT PRIMARY KEY,
                    `users`           VARCHAR(100) NOT NULL,
                    `table_name`      VARCHAR(100) NOT NULL,
                    `field_name`      VARCHAR(100) NOT NULL,
                    `custom_category` VARCHAR(100) NOT NULL
                )
            """)

            if not create_result['success']:
                return False, create_result['message']

            return True, "已创建custom表"

        # 检查是否有custom_category字段
        result = db_manager.query("DESCRIBE `ai_custom`")
        if not result['success']:
            return False, result['message']

        columns = [col['Field'] for col in result['data']]
        if 'custom_category' not in columns:
            # 添加字段
            alter_result = db_manager.update("ALTER TABLE `ai_custom` ADD COLUMN `custom_category` VARCHAR(100) NOT NULL")
            if not alter_result['success']:
                return False, alter_result['message']

            return True, "已添加custom_category字段"

        return True, None
    except Exception as e:
        return False, f"表结构检查错误: {str(e)}"


def insert_field_records(username, table_name, field_names, custom_category):
    """插入新记录到custom表"""
    # 先检查表结构
    success, err = check_custom_table_exists()
    if not success:
        return False, err

    # 逐条插入记录
    success_count = 0
    for field in field_names:
        record = (username, table_name, field, custom_category)
        success, msg = execute_sql_update(
            "INSERT INTO `ai_custom` (`users`, `table_name`, `field_name`, `custom_category`) VALUES (%s, %s, %s, %s)",
            record
        )
        if success:
            success_count += 1
        else:
            # 如果有一条失败，返回错误信息
            return False, f"插入字段 '{field}' 时出错: {msg}"

    return True, f"成功添加 {success_count} 条记录"


# ------------------------------
# 删除功能相关函数
# ------------------------------
def get_all_records(page=1, page_size=10):
    """分页获取custom表所有记录"""
    # 获取总记录数
    count_result, err = execute_sql_query("SELECT COUNT(*) as total FROM `ai_custom`")
    if err:
        return [], 0, err

    total = count_result[0]['total'] if count_result else 0

    # 分页查询
    offset = (page - 1) * page_size
    records, err = execute_sql_query(f"""
        SELECT id, users, table_name, field_name, custom_category 
        FROM `ai_custom` 
        ORDER BY id DESC 
        LIMIT {page_size} OFFSET {offset}
    """)

    if err:
        return [], 0, err

    return records, total, None


def delete_records(record_ids):
    """批量删除记录"""
    if not record_ids:
        return False, "请选择要删除的记录"

    # 构建IN查询
    placeholders = ", ".join(["%s"] * len(record_ids))
    success, msg = execute_sql_update(
        f"DELETE FROM `ai_custom` WHERE id IN ({placeholders})",
        record_ids
    )

    if success:
        return True, f"成功删除 {len(record_ids)} 条记录"
    else:
        return False, msg


# ------------------------------
# 修改功能相关函数
# ------------------------------
def get_all_record_ids():
    """获取所有记录ID用于选择"""
    records, err = execute_sql_query("SELECT id FROM `ai_custom` ORDER BY id DESC")
    if err:
        return [], err

    ids = [row['id'] for row in records]
    return ids, None


def get_record_by_id(record_id):
    """根据ID查询单条记录"""
    records, err = execute_sql_query("SELECT * FROM `ai_custom` WHERE id = %s", (record_id,))
    if err:
        return None, err

    return records[0] if records else None, None


def update_record(record_id, new_users, new_category):
    """更新记录（用户名和类别）"""
    success, msg = execute_sql_update(
        "UPDATE `ai_custom` SET `users` = %s, `custom_category` = %s WHERE id = %s",
        (new_users, new_category, record_id)
    )

    if success:
        return True, "记录更新成功"
    else:
        return False, msg


# ------------------------------
# 查询功能相关函数
# ------------------------------
def get_distinct_values(field):
    """获取指定字段的 distinct 值"""
    records, err = execute_sql_query(f"SELECT DISTINCT `{field}` FROM `ai_custom` WHERE `{field}` != ''")
    if err:
        return [], err

    values = [row[field] for row in records]
    return values, None


def query_records(conditions):
    """多条件查询记录"""
    # 构建查询条件
    where_clause = []
    values = []
    for key, value in conditions.items():
        if value:
            where_clause.append(f"`{key}` LIKE %s")
            values.append(f"%{value}%")

    sql = "SELECT * FROM `ai_custom`"
    if where_clause:
        sql += f" WHERE {' AND '.join(where_clause)}"
    sql += " ORDER BY id DESC"

    records, err = execute_sql_query(sql, values)
    if err:
        return [], err

    return records, None
