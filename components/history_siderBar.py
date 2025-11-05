
import streamlit as st

# ====================
#  UI 渲染函数
# ====================
def render_history_sidebar(user_history):
    """
    一个可复用的函数，用于在侧边栏渲染用户的查询历史记录。
    """
    st.sidebar.title("查询历史")

    if user_history is None:
        st.sidebar.info("暂无查询记录。")
        return

    # 直接遍历即可，因为我们用 insert(0, ...) 保证了最新的在最前面
    for index, record in enumerate(user_history):
        with st.sidebar.expander(f"{record['question']}"):
            st.code(record['sql_query'], language='sql')
            st.caption(f"查询时间: {record['timestamp']}")

    if st.sidebar.button("清空历史记录", key="clear_history"):
        st.session_state.query_history = []
        st.rerun()