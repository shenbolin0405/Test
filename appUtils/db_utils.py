from appUtils.session_manager import get_session_value
import streamlit as st

def execute_query(sql, params=None):
    """执行SQL查询并返回结果"""
    db_manager = get_session_value('db_manager')
    if not db_manager:
        st.error("数据库管理器未初始化")
        return None, None

    try:
        # 判断查询类型
        sql_lower = sql.lower().strip()

        if sql_lower.startswith('select'):
            result = db_manager.query(sql, params)
            if result['success']:
                return result['data'], None
            else:
                st.error(f"查询失败: {result['message']}")
                return None, None
        elif sql_lower.startswith('delete'):
            result = db_manager.delete(sql, params)
            if result['success']:
                return None, result['data']
            else:
                st.error(f"删除失败: {result['message']}")
                return None, None
        else:
            result = db_manager.update(sql, params)
            if result['success']:
                return None, result['data']
            else:
                st.error(f"执行失败: {result['message']}")
                return None, None
    except Exception as e:
        st.error(f"执行错误：{str(e)}\n问题SQL：{sql}")
        return None, None