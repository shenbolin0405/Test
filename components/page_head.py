import streamlit as st

def render_page_header(title: str):
    """
    渲染每个页面的通用页眉，包括Logo和动态标题。

    参数:
    - title (str): 要显示的页面标题。
    """

    # --- 组合所有需要的 CSS ---
    # 将多个CSS块合并到一个st.markdown调用中，效率更高
    st.markdown(
        """
        <style>
            /* 隐藏侧边栏导航中的第一个项目（即主入口app） */
            [data-testid="stSidebarNavItems"] > li:first-child {
                display: none;
            }
        </style>
        """,
        unsafe_allow_html=True
    )
    # 使用传入的参数作为标题
    st.title(title)

    # 在页眉下方添加一个分隔线，使布局更清晰
    st.divider()