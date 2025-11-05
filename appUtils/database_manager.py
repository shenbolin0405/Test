#database_manager.py
from pymysql import Error
import pymysql
import pymysql.cursors

import streamlit as st

from appUtils.session_manager import set_session_value


class DatabaseManager:

    def __init__(self):
        """初始化数据库管理器 - 使用固定的连接参数"""
        self.host = st.secrets["MYSQL_HOST"]
        self.port = st.secrets["MYSQL_PORT"]
        self.database = st.secrets["MYSQL_DATABASE"]
        self.user = st.secrets["MYSQL_USER"]
        self.password = st.secrets["MYSQL_PASSWORD"]

        # charset 仍然可以是一个合理的默认值，因为它不属于敏感信息
        self.charset = 'utf8mb4'

    def _get_connection(self):
        """获取数据库连接"""
        try:
            connection = pymysql.connect(
                host=self.host,
                port=self.port,
                database=self.database,
                user=self.user,
                password=self.password,
                charset=self.charset,
                ssl=False,
                cursorclass=pymysql.cursors.DictCursor  # <--- 添加这一行
            )
            set_session_value('db_connection', True)
            return connection
        except Error as e:
            raise Exception(f"1-数据库连接失败: {str(e)}")

    def _close_connection(self, connection):
        """关闭数据库连接"""
        try:
            # PyMySQL 只需要检查 connection 对象是否存在即可
            if connection:
                connection.close()
        except Error:
            pass

    # ==================== 基础CRUD操作 ====================

    def query(self, sql, params=None):
        """查询方法 - 执行SELECT语句，返回查询数据"""
        if not sql:
            return {"success": False, "error_code": "6", "message": "SQL语句不能为空"}

        connection = None
        try:
            connection = self._get_connection()
            cursor = connection.cursor()
            cursor.execute(sql, params or ())
            result = cursor.fetchall()
            cursor.close()
            return {"success": True, "data": result, "message": f"查询成功，返回{len(result)}条记录"}

        except Error as e:
            return {"success": False, "error_code": "2", "message": f"查询失败: {str(e)}"}
        finally:
            self._close_connection(connection)

    def insert(self, sql, params=None):
        """插入方法 - 执行INSERT语句，返回新插入行的ID"""
        if not sql:
            return {"success": False, "error_code": "6", "message": "SQL语句不能为空"}

        connection = None
        try:
            connection = self._get_connection()
            cursor = connection.cursor()
            cursor.execute(sql, params or ())
            connection.commit()
            last_id = cursor.lastrowid  # 获取新插入行的自增ID
            cursor.close()
            return {"success": True, "data": last_id, "message": f"插入成功，新记录ID为: {last_id}"}

        except Error as e:
            if connection:
                try:
                    connection.rollback()
                except Error:
                    pass
            return {"success": False, "error_code": "3", "message": f"插入失败: {str(e)}"}
        finally:
            self._close_connection(connection)

    def update(self, sql, params=None):
        """修改方法 - 执行UPDATE语句，返回修改行数"""
        if not sql:
            return {"success": False, "error_code": "6", "message": "SQL语句不能为空"}

        connection = None
        try:
            connection = self._get_connection()
            cursor = connection.cursor()
            cursor.execute(sql, params or ())
            connection.commit()
            affected_rows = cursor.rowcount
            cursor.close()
            return {"success": True, "data": affected_rows, "message": f"修改成功，影响{affected_rows}行"}

        except Error as e:
            if connection:
                try:
                    connection.rollback()
                except Error:
                    pass
            return {"success": False, "error_code": "4", "message": f"修改失败: {str(e)}"}
        finally:
            self._close_connection(connection)

    def delete(self, sql, params=None):
        """删除方法 - 执行DELETE语句，返回删除行数"""
        if not sql:
            return {"success": False, "error_code": "6", "message": "SQL语句不能为空"}

        connection = None
        try:
            connection = self._get_connection()
            cursor = connection.cursor()
            cursor.execute(sql, params or ())
            connection.commit()
            affected_rows = cursor.rowcount
            cursor.close()
            return {"success": True, "data": affected_rows, "message": f"删除成功，删除{affected_rows}行"}

        except Error as e:
            if connection:
                try:
                    connection.rollback()
                except Error:
                    pass
            return {"success": False, "error_code": "5", "message": f"删除失败: {str(e)}"}
        finally:
            self._close_connection(connection)

    def test_connection(self):
        """测试数据库连接"""
        try:
            connection = self._get_connection()
            # _get_connection 成功后，connection 对象就会存在
            if connection:
                self._close_connection(connection)
                return {"success": True, "message": "数据库连接成功"}

            # 如果 connection 为 None (虽然你的代码会抛出异常而不是返回None)
            return {"success": False, "error_code": "1", "message": "数据库连接失败"}
        except Exception as e:
            # _get_connection 失败会在这里被捕获
            return {"success": False, "error_code": "1", "message": f"数据库连接失败: {str(e)}"}
