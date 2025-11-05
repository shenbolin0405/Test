# session_manager.py
import streamlit as st


def init_session_state():
    """初始化Session状态"""
    if 'db_connection' not in st.session_state:
        st.session_state.db_connection = None
    if 'db_manager' not in st.session_state:
        st.session_state.db_manager = None
    if 'username' not in st.session_state:
        st.session_state.username = None
    if 'user_id' not in st.session_state:
        st.session_state.user_id = None
    if 'show_history' not in st.session_state:
        st.session_state.show_history = False
    if 'last_history_sql' not in st.session_state:
        st.session_state.last_history_sql = ""
    if 'history_records' not in st.session_state:
        st.session_state.history_records = []
    if 'history_refresh' not in st.session_state:
        st.session_state.history_refresh = False
    if 'selected_history_id' not in st.session_state:
        st.session_state.selected_history_id = None
    if 'history_expanded' not in st.session_state:
        st.session_state.history_expanded = {}
    if 'saved_result_df' not in st.session_state:
        st.session_state.saved_result_df = None
    if 'saved_affected_rows' not in st.session_state:
        st.session_state.saved_affected_rows = None
    if 'last_query_success' not in st.session_state:
        st.session_state.last_query_success = False
    # 后增session管理
    if 'connection_params' not in st.session_state:
        st.session_state.connection_params = {}
    if 'messages' not in st.session_state:
        st.session_state.messages = []
    if 'table_columns' not in st.session_state:
        st.session_state.table_columns = {}
    if 'table_info' not in st.session_state:
        st.session_state.table_info = ""
    # 重定向参数
    if 'redirect_params' not in st.session_state:
        st.session_state.redirect_params = {}

    # 新增session状态 - 用于自定义字段功能
    if 'selected_custom_function' not in st.session_state:
        st.session_state.selected_custom_function = None
    if 'need_rerun' not in st.session_state:
        st.session_state.need_rerun = False


def get_session_value(key, default=None):
    """获取会话状态值"""
    return st.session_state.get(key, default)


def set_session_value(key, value):
    """设置会话状态值"""
    st.session_state[key] = value


def clear_session():
    """清除所有会话状态"""
    keys = list(st.session_state.keys())
    for key in keys:
        del st.session_state[key]


def login_user(username, user_id):
    """用户登录"""
    st.session_state.logged_in = True
    st.session_state.username = username
    st.session_state.user_id = user_id


def logout_user():
    """用户登出"""
    st.session_state.logged_in = False
    st.session_state.username = None
    st.session_state.user_id = None


def connect_database(db_manager, permission_checker):
    """连接数据库"""
    st.session_state.db_connected = True
    st.session_state.db_manager = db_manager
    st.session_state.permission_checker = permission_checker


def disconnect_database():
    """断开数据库连接"""
    st.session_state.db_connected = False
    st.session_state.db_manager = None
    st.session_state.permission_checker = None
    st.session_state.history_records = []
    st.session_state.saved_result_df = None
    st.session_state.saved_affected_rows = None
    st.session_state.last_query_success = False


def save_query_result(df, affected_rows=None):
    """保存查询结果"""
    st.session_state.saved_result_df = df
    st.session_state.saved_affected_rows = affected_rows
    st.session_state.last_query_success = True


def clear_query_result():
    """清除查询结果"""
    st.session_state.saved_result_df = None
    st.session_state.saved_affected_rows = None
    st.session_state.last_query_success = False


def add_nl_query_history(query):
    """添加自然语言查询历史"""
    st.session_state.nl_query_history.append(query)


def clear_nl_query_history():
    """清除自然语言查询历史"""
    st.session_state.nl_query_history = []


def set_history_records(records):
    """设置历史记录"""
    st.session_state.history_records = records


def update_history_expanded(history_id, expanded):
    """更新历史记录展开状态"""
    st.session_state.history_expanded[history_id] = expanded


def set_last_history_sql(sql):
    """设置最后的历史SQL"""
    st.session_state.last_history_sql = sql