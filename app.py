import streamlit as st
from userLogin import authenticator

# 设置页面配置
st.set_page_config(
    page_title="登录",
    page_icon="👋",
    layout="centered"
)


st.markdown(
    """
    <style>
    [data-testid="stSidebarNavItems"] > li:first-child {
        display: none;
    }
    </style>
    """,
    unsafe_allow_html=True
)

# 1. 初始化会话状态
authenticator.initialize_session_state()

# 2. 检查用户是否已经登录
if authenticator.is_logged_in():
    # 如果用户已登录，但不知何故又访问了主登录页，
    # 我们直接将他们重定向到默认的功能页面，避免混淆。
    st.switch_page("pages/1_数据查询.py")

# 3. 如果用户未登录，则显示登录表单
#    login_form 函数内部已经包含了登录成功后跳转的逻辑。
authenticator.login_form()

# 定义隐藏右上角菜单和 "Deploy" 按钮的 CSS
hide_streamlit_style = """
<style>
/* 隐藏右上角的 Deploy 按钮 */
div[data-testid="stToolbar"] {
    visibility: hidden;
    height: 0%;
    position: fixed;
}

/* 隐藏 Streamlit 菜单 (三条杠) */
#MainMenu {visibility: hidden;}

/* 隐藏页脚 */
footer {visibility: hidden;}
</style>
"""

# 应用 CSS
st.markdown(hide_streamlit_style, unsafe_allow_html=True)