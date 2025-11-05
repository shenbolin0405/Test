# history_manager.py

from .database_manager import DatabaseManager


class HistoryManager:

    def __init__(self):
        """
        初始化历史记录管理器，并创建一个 DatabaseManager 实例。
        """
        self.db_manager = DatabaseManager()
        self.table_name = "ai_user_history"  # 将表名定义在这里，方便未来修改
        self.users_table_name = "sys_user"  # 用户表名
        self.history_table_name = "ai_user_history" # 查询历史表

    def add_history_record(self, user_id: int, history_content: str, sql_template: str):
        """
        向数据库中插入一条新的用户查询历史记录。
        is_helpful 字段默认为 NULL (未评价)。

        Args:
            user_id (int): 当前登录用户的ID。
            history_content (str): 用户提出的自然语言问题。
            sql_template (str): Vanna 生成的SQL查询语句。

        Returns:
            dict: 返回 DatabaseManager 的 insert 方法的结果。
        """
        # 1. 构建 INSERT SQL 语句
        #    - 使用 %s 作为占位符，防止SQL注入。
        #    - history_time 会自动使用数据库的当前时间 (CURRENT_TIMESTAMP)。
        #    - is_helpful 默认为 NULL。
        sql = f"""
            INSERT INTO {self.table_name} 
            (user_id, history_content, sql_template, history_time) 
            VALUES (%s, %s, %s, CURRENT_TIMESTAMP)
        """

        # 2. 准备要插入的数据
        #    - 参数的顺序必须与 SQL 语句中 %s 的顺序完全一致。
        params = (user_id, history_content, sql_template)

        # 3. 调用 DatabaseManager 的 insert 方法执行插入
        print(f"正在向数据库插入历史记录: user_id={user_id}, content='{history_content}'")
        result = self.db_manager.insert(sql, params)

        if result["success"]:
            print(f"历史记录插入成功，ID: {result['data']}")
        else:
            print(f"历史记录插入失败: {result['message']}")

        return result

    def update_feedback(self, history_id: int, is_helpful: int):
        """
        更新某条历史记录的反馈状态 (is_helpful)。

        Args:
            history_id (int): 要更新的历史记录的ID。
            is_helpful (int): 反馈状态，1 表示有帮助，0 表示无帮助。

        Returns:
            dict: 返回 DatabaseManager 的 update 方法的结果。
        """
        if is_helpful not in [0, 1]:
            return {"success": False, "message": "is_helpful 的值只能是 0 或 1"}

        sql = f"UPDATE {self.table_name} SET is_helpful = %s WHERE history_id = %s"
        params = (is_helpful, history_id)

        print(f"正在更新 history_id={history_id} 的反馈为 is_helpful={is_helpful}")
        result = self.db_manager.update(sql, params)

        if result["success"]:
            print(f"反馈更新成功，影响行数: {result['data']}")
        else:
            print(f"反馈更新失败: {result['message']}")

        return result

    def get_user_id_by_username(self, username: str) -> int:
        """
        根据用户名查询用户表，获取对应的 user_id。

        Args:
            username (str): 从 session_state 中获取的当前登录用户名。

        Returns:
            int: 用户的ID。如果找不到用户或发生错误，则返回一个默认值（例如 0 或 -1）。
        """
        if not username:
            print("WARNING: 用户名为空，无法查询 user_id。")
            return 0  # 返回一个表示“游客”或“未知用户”的ID

        # 1. 构建 SELECT SQL 语句
        sql = f"SELECT user_id FROM {self.users_table_name} WHERE user_name = %s"
        params = (username,)

        # 2. 调用 DatabaseManager 的 query 方法
        result = self.db_manager.query(sql, params)

        # 3. 处理查询结果
        if result["success"] and result["data"]:
            # 查询成功，并且找到了数据
            user_id = result["data"][0]['user_id']
            print(f"成功找到用户 '{username}' 的 ID: {user_id}")
            return user_id
        elif result["success"]:
            # 查询成功，但没有找到匹配的用户
            print(f"WARNING: 数据库中未找到用户名为 '{username}' 的记录。")
            return 0
        else:
            # 查询本身失败
            print(f"ERROR: 查询 user_id 时出错: {result['message']}")
            return 0  # 发生数据库错误时也返回默认ID

    def get_history_by_user_id(self, user_id: int, limit: int = 20):
        """
        根据 user_id 从数据库查询用户的查询历史。

        Args:
            user_id (int): 用户的ID。
            limit (int): 最多返回多少条记录。

        Returns:
            list: 一个包含历史记录字典的列表，或者空列表。
        """
        print(f"正在为 user_id={user_id} 从数据库加载历史记录...")
        sql = f"""
            SELECT 
                history_content AS question, 
                sql_template AS sql_query, 
                history_time AS timestamp 
            FROM {self.history_table_name} 
            WHERE user_id = %s 
            ORDER BY history_time DESC 
            LIMIT %s
        """
        params = (user_id, limit)

        result = self.db_manager.query(sql, params)

        if result["success"] and result["data"]:
            # 将 datetime 对象转换为字符串，以便在 expander 中显示
            for record in result["data"]:
                if record['timestamp']:
                    record['timestamp'] = record['timestamp'].strftime("%Y-%m-%d %H:%M:%S")
            return result["data"]

        return []  # 如果没有数据或查询失败，返回空列表

    def clear_history_for_user(self, user_id: int):
        """清空指定用户的所有历史记录"""
        sql = f"DELETE FROM {self.history_table_name} WHERE user_id = %s"
        params = (user_id,)
        return self.db_manager.delete(sql, params)